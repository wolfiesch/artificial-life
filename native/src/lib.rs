//! Native Flow-Lenia step, measured against the NumPy reference.
//!
//! Three things make this faster than the array formulation, in descending
//! order of effect as measured on a stocked tank:
//!
//! 1. **Sparsity.** A stocked world is about 95 percent empty. The array
//!    transport sweeps sixteen offset pairs across every cell regardless; the
//!    scatter here walks the source once and skips empty water outright.
//! 2. **Fusion.** Flow is never materialised. Velocity is derived per cell,
//!    inside the transport loop, only where there is matter to move, so the
//!    gradient work also skips the empty 95 percent.
//! 3. **Parallel kernels.** The per-kernel inverse transforms are independent,
//!    so they run across cores and reduce by target channel afterwards.
//!
//! This is a measured backend, not a source of truth. It cannot be bit-exact
//! with NumPy because the transform implementation and summation order differ.
//! `alien_garden.flow_lenia` remains the reference.

mod fft;
mod protocol;

use fft::Fft2Plan;
use numpy::{PyArray3, PyArray4, PyReadonlyArray2, PyReadonlyArray3, PyReadonlyArray4, ToPyArray};
use pyo3::prelude::*;
use rayon::prelude::*;
use rustfft::num_complex::Complex64;

struct KernelPlan {
    source: usize,
    target: usize,
    growth_center: f64,
    growth_width: f64,
    growth_weight: f64,
    spectrum: Vec<Complex64>,
}

#[pyclass]
pub struct NativeFlowLenia {
    height: usize,
    width: usize,
    channels: usize,
    time_step: f64,
    temperature: f64,
    concentration_threshold: f64,
    concentration_power: f64,
    offset_low: i64,
    offset_high: i64,
    kernels: Vec<KernelPlan>,
    sources: Vec<usize>,
    plan: Fft2Plan,
}

fn live_offsets(temperature: f64) -> (i64, i64) {
    (
        (-0.5 - temperature).floor() as i64 + 1,
        (1.5 + temperature).ceil() as i64 - 1,
    )
}

#[inline(always)]
fn wrap(value: i64, size: i64) -> usize {
    let mut v = value % size;
    if v < 0 {
        v += size;
    }
    v as usize
}

impl NativeFlowLenia {
    /// Validate a `[channels, height, width]` array and flatten it.
    fn flat_fields(&self, fields: &PyReadonlyArray3<'_, f64>) -> PyResult<Vec<f64>> {
        let view = fields.as_array();
        if view.shape() != [self.channels, self.height, self.width] {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "fields shape does not match the configured world",
            ));
        }
        Ok(view.to_owned().iter().copied().collect())
    }

    /// Dense growth landscape per target channel.
    fn affinity_impl(&self, fields: &[f64]) -> Vec<f64> {
        let cells = self.height * self.width;
        let spectrum_len = self.plan.spectrum_len();

        // One forward transform per distinct source channel, not per kernel.
        let mut source_spectra = vec![Complex64::new(0.0, 0.0); self.sources.len() * spectrum_len];
        source_spectra
            .par_chunks_mut(spectrum_len)
            .zip(self.sources.par_iter())
            .for_each(|(slot, &channel)| {
                let mut scratch = self.plan.scratch();
                self.plan
                    .forward(&fields[channel * cells..(channel + 1) * cells], slot, &mut scratch);
            });

        let index_of = |channel: usize| {
            self.sources.iter().position(|&c| c == channel).expect("source channel")
        };

        // Each kernel produces its own contribution so the inverse transforms
        // are embarrassingly parallel; they are reduced by target afterwards.
        let contributions: Vec<(usize, Vec<f64>)> = self
            .kernels
            .par_iter()
            .map(|kernel| {
                let mut scratch = self.plan.scratch();
                let base = index_of(kernel.source) * spectrum_len;
                let mut product = vec![Complex64::new(0.0, 0.0); spectrum_len];
                for (slot, (source, kernel_value)) in product.iter_mut().zip(
                    source_spectra[base..base + spectrum_len]
                        .iter()
                        .zip(kernel.spectrum.iter()),
                ) {
                    *slot = source * kernel_value;
                }
                let mut neighborhood = vec![0.0f64; cells];
                self.plan.inverse(&mut product, &mut neighborhood, &mut scratch);

                // Fuse the growth curve and its weight into the output pass.
                let denominator = 2.0 * kernel.growth_width * kernel.growth_width;
                for value in neighborhood.iter_mut() {
                    let offset = *value - kernel.growth_center;
                    *value = kernel.growth_weight
                        * (2.0 * (-(offset * offset) / denominator).exp() - 1.0);
                }
                (kernel.target, neighborhood)
            })
            .collect();

        let mut affinity = vec![0.0f64; self.channels * cells];
        for (target, contribution) in contributions {
            let slice = &mut affinity[target * cells..(target + 1) * cells];
            for (slot, value) in slice.iter_mut().zip(contribution.iter()) {
                *slot += *value;
            }
        }
        affinity
    }

    /// Periodic Sobel at one cell, matching `flow_lenia.transport.periodic_sobel`.
    #[inline(always)]
    fn sobel_at(&self, field: &[f64], y: usize, x: usize) -> (f64, f64) {
        let h = self.height as i64;
        let w = self.width as i64;
        let yi = y as i64;
        let xi = x as i64;
        let north = wrap(yi - 1, h) * self.width;
        let here = y * self.width;
        let south = wrap(yi + 1, h) * self.width;
        let west = wrap(xi - 1, w);
        let east = wrap(xi + 1, w);

        let nw = field[north + west];
        let nn = field[north + x];
        let ne = field[north + east];
        let ww = field[here + west];
        let ee = field[here + east];
        let sw = field[south + west];
        let ss = field[south + x];
        let se = field[south + east];

        (
            (sw + 2.0 * ss + se - nw - 2.0 * nn - ne) / 8.0,
            (ne + 2.0 * ee + se - nw - 2.0 * ww - sw) / 8.0,
        )
    }

    /// Fused flow and scatter transport over occupied cells only.
    fn transport_fused(&self, fields: &[f64], affinity: &[f64], total: &[f64]) -> Vec<f64> {
        let cells = self.height * self.width;
        let square_area = (2.0 * self.temperature) * (2.0 * self.temperature);
        let h = self.height as i64;
        let w = self.width as i64;

        let partials: Vec<Vec<f64>> = (0..self.channels)
            .into_par_iter()
            .map(|channel| {
                let mut out = vec![0.0f64; cells];
                let matter = &fields[channel * cells..(channel + 1) * cells];
                let target_affinity = &affinity[channel * cells..(channel + 1) * cells];
                for y in 0..self.height {
                    for x in 0..self.width {
                        let index = y * self.width + x;
                        let mass = matter[index];
                        if mass == 0.0 {
                            continue;
                        }
                        // Velocity is derived here rather than materialised for
                        // the whole grid, so empty water costs nothing.
                        let concentration =
                            (total[index] / self.concentration_threshold).powf(self.concentration_power);
                        let alpha = concentration.clamp(0.0, 1.0);
                        let (crowd_y, crowd_x) = self.sobel_at(total, y, x);
                        let (aff_y, aff_x) = self.sobel_at(target_affinity, y, x);
                        let velocity_y = (1.0 - alpha) * aff_y - alpha * crowd_y;
                        let velocity_x = (1.0 - alpha) * aff_x - alpha * crowd_x;

                        let target_y = y as f64 + self.time_step * velocity_y;
                        let target_x = x as f64 + self.time_step * velocity_x;
                        let base_y = target_y.floor();
                        let base_x = target_x.floor();
                        let scaled = mass / square_area;

                        for offset_y in self.offset_low..=self.offset_high {
                            let destination_y = base_y + offset_y as f64;
                            let overlap_y = (target_y + self.temperature)
                                .min(destination_y + 0.5)
                                - (target_y - self.temperature).max(destination_y - 0.5);
                            if overlap_y <= 0.0 {
                                continue;
                            }
                            let row = wrap(destination_y as i64, h) * self.width;
                            let row_weight = scaled * overlap_y;
                            for offset_x in self.offset_low..=self.offset_high {
                                let destination_x = base_x + offset_x as f64;
                                let overlap_x = (target_x + self.temperature)
                                    .min(destination_x + 0.5)
                                    - (target_x - self.temperature).max(destination_x - 0.5);
                                if overlap_x <= 0.0 {
                                    continue;
                                }
                                out[row + wrap(destination_x as i64, w)] +=
                                    row_weight * overlap_x;
                            }
                        }
                    }
                }
                out
            })
            .collect();

        let mut result = vec![0.0f64; self.channels * cells];
        for (channel, partial) in partials.into_iter().enumerate() {
            result[channel * cells..(channel + 1) * cells].copy_from_slice(&partial);
        }
        result
    }
}

#[pymethods]
impl NativeFlowLenia {
    #[new]
    #[allow(clippy::too_many_arguments)]
    fn new(
        height: usize,
        width: usize,
        channels: usize,
        time_step: f64,
        temperature: f64,
        concentration_threshold: f64,
        concentration_power: f64,
        kernel_fields: Vec<PyReadonlyArray2<f64>>,
        kernel_meta: Vec<(usize, usize, f64, f64, f64)>,
    ) -> PyResult<Self> {
        if kernel_fields.len() != kernel_meta.len() {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "kernel field and metadata counts differ",
            ));
        }
        let plan = Fft2Plan::new(height, width);
        let mut scratch = plan.scratch();
        let mut kernels = Vec::with_capacity(kernel_meta.len());
        for (field, meta) in kernel_fields.iter().zip(kernel_meta.iter()) {
            let owned = field.as_array().to_owned();
            let flat: Vec<f64> = owned.iter().copied().collect();
            let mut spectrum = vec![Complex64::new(0.0, 0.0); plan.spectrum_len()];
            plan.forward(&flat, &mut spectrum, &mut scratch);
            let (source, target, growth_center, growth_width, growth_weight) = *meta;
            kernels.push(KernelPlan {
                source,
                target,
                growth_center,
                growth_width,
                growth_weight,
                spectrum,
            });
        }
        let mut sources: Vec<usize> = kernels.iter().map(|k| k.source).collect();
        sources.sort_unstable();
        sources.dedup();
        let (offset_low, offset_high) = live_offsets(temperature);
        Ok(Self {
            height,
            width,
            channels,
            time_step,
            temperature,
            concentration_threshold,
            concentration_power,
            offset_low,
            offset_high,
            kernels,
            sources,
            plan,
        })
    }

    /// Advance one step. Input and output are `[channels, height, width]` f64.
    fn step<'py>(
        &self,
        py: Python<'py>,
        fields: PyReadonlyArray3<'py, f64>,
    ) -> PyResult<Bound<'py, PyArray3<f64>>> {
        let view = fields.as_array();
        let shape = view.shape();
        if shape != [self.channels, self.height, self.width] {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "fields shape does not match the configured world",
            ));
        }
        let owned = view.to_owned();
        let flat: Vec<f64> = owned.iter().copied().collect();
        let cells = self.height * self.width;

        let result = py.allow_threads(|| {
            let mut total = vec![0.0f64; cells];
            for channel in 0..self.channels {
                let slice = &flat[channel * cells..(channel + 1) * cells];
                for (slot, value) in total.iter_mut().zip(slice.iter()) {
                    *slot += *value;
                }
            }
            let affinity = self.affinity_impl(&flat);
            self.transport_fused(&flat, &affinity, &total)
        });

        let array = ndarray::Array3::from_shape_vec(
            (self.channels, self.height, self.width),
            result,
        )
        .expect("result shape");
        Ok(array.to_pyarray(py))
    }

    /// Growth landscape per target channel, shape `[channels, height, width]`.
    ///
    /// Exposed so `heredity.advance_behavioral_state` can drive this backend.
    /// It needs the three stages separately because it scales the velocity by a
    /// per-cell mobility packet between flow and transport.
    fn affinity<'py>(
        &self,
        py: Python<'py>,
        fields: PyReadonlyArray3<'py, f64>,
    ) -> PyResult<Bound<'py, PyArray3<f64>>> {
        let flat = self.flat_fields(&fields)?;
        let result = py.allow_threads(|| self.affinity_impl(&flat));
        Ok(ndarray::Array3::from_shape_vec(
            (self.channels, self.height, self.width),
            result,
        )
        .expect("affinity shape")
        .to_pyarray(py))
    }

    /// Velocity field, shape `[channels, 2, height, width]`.
    #[pyo3(signature = (fields, affinity=None))]
    fn flow<'py>(
        &self,
        py: Python<'py>,
        fields: PyReadonlyArray3<'py, f64>,
        affinity: Option<PyReadonlyArray3<'py, f64>>,
    ) -> PyResult<Bound<'py, PyArray4<f64>>> {
        let flat = self.flat_fields(&fields)?;
        let supplied = match affinity {
            Some(array) => Some(self.flat_fields(&array)?),
            None => None,
        };
        let result = py.allow_threads(|| {
            let landscape = supplied.unwrap_or_else(|| self.affinity_impl(&flat));
            protocol::flow_dense(
                &flat,
                &landscape,
                self.channels,
                self.height,
                self.width,
                self.concentration_threshold,
                self.concentration_power,
            )
        });
        Ok(ndarray::Array4::from_shape_vec(
            (self.channels, 2, self.height, self.width),
            result,
        )
        .expect("flow shape")
        .to_pyarray(py))
    }

    /// Move matter through a supplied velocity field.
    fn transport<'py>(
        &self,
        py: Python<'py>,
        fields: PyReadonlyArray3<'py, f64>,
        velocity: PyReadonlyArray4<'py, f64>,
    ) -> PyResult<Bound<'py, PyArray3<f64>>> {
        let flat = self.flat_fields(&fields)?;
        let view = velocity.as_array();
        if view.shape() != [self.channels, 2, self.height, self.width] {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "velocity shape does not match the configured world",
            ));
        }
        let flow: Vec<f64> = view.to_owned().iter().copied().collect();
        let result = py.allow_threads(|| {
            protocol::transport_dense(
                &flat,
                &flow,
                self.channels,
                self.height,
                self.width,
                self.time_step,
                self.temperature,
            )
        });
        Ok(ndarray::Array3::from_shape_vec(
            (self.channels, self.height, self.width),
            result,
        )
        .expect("transport shape")
        .to_pyarray(py))
    }

    #[getter]
    fn backend_name(&self) -> &str {
        "rust_native"
    }
}

#[pymodule]
fn alien_garden_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<NativeFlowLenia>()?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
