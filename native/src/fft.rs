//! Two dimensional real FFT over a periodic field.
//!
//! Row transforms are real-to-complex, which halves both the work and the
//! spectrum, and column transforms are complex. Plans are built once and shared,
//! because planning dominates a single transform at these sizes.

use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};
use rustfft::num_complex::Complex64;
use rustfft::{Fft, FftPlanner};
use std::sync::Arc;

pub struct Fft2Plan {
    pub height: usize,
    pub width: usize,
    pub spectrum_width: usize,
    row_forward: Arc<dyn RealToComplex<f64>>,
    row_inverse: Arc<dyn ComplexToReal<f64>>,
    column_forward: Arc<dyn Fft<f64>>,
    column_inverse: Arc<dyn Fft<f64>>,
    normalization: f64,
}

/// Reusable per-call scratch so a transform allocates nothing.
pub struct Fft2Scratch {
    row: Vec<f64>,
    row_spectrum: Vec<Complex64>,
    column: Vec<Complex64>,
    row_scratch: Vec<Complex64>,
    column_scratch: Vec<Complex64>,
}

impl Fft2Plan {
    pub fn new(height: usize, width: usize) -> Self {
        let mut real_planner = RealFftPlanner::<f64>::new();
        let mut planner = FftPlanner::<f64>::new();
        Self {
            height,
            width,
            spectrum_width: width / 2 + 1,
            row_forward: real_planner.plan_fft_forward(width),
            row_inverse: real_planner.plan_fft_inverse(width),
            column_forward: planner.plan_fft_forward(height),
            column_inverse: planner.plan_fft_inverse(height),
            normalization: 1.0 / (height as f64 * width as f64),
        }
    }

    pub fn spectrum_len(&self) -> usize {
        self.height * self.spectrum_width
    }

    pub fn scratch(&self) -> Fft2Scratch {
        Fft2Scratch {
            row: vec![0.0; self.width],
            row_spectrum: vec![Complex64::new(0.0, 0.0); self.spectrum_width],
            column: vec![Complex64::new(0.0, 0.0); self.height],
            row_scratch: vec![
                Complex64::new(0.0, 0.0);
                self.row_forward.get_scratch_len().max(self.row_inverse.get_scratch_len())
            ],
            column_scratch: vec![
                Complex64::new(0.0, 0.0);
                self.column_forward
                    .get_inplace_scratch_len()
                    .max(self.column_inverse.get_inplace_scratch_len())
            ],
        }
    }

    /// Real field of `height * width` into a `height * spectrum_width` spectrum.
    pub fn forward(&self, field: &[f64], spectrum: &mut [Complex64], scratch: &mut Fft2Scratch) {
        for y in 0..self.height {
            scratch.row.copy_from_slice(&field[y * self.width..(y + 1) * self.width]);
            self.row_forward
                .process_with_scratch(
                    &mut scratch.row,
                    &mut scratch.row_spectrum,
                    &mut scratch.row_scratch,
                )
                .expect("row forward transform");
            spectrum[y * self.spectrum_width..(y + 1) * self.spectrum_width]
                .copy_from_slice(&scratch.row_spectrum);
        }
        for x in 0..self.spectrum_width {
            for y in 0..self.height {
                scratch.column[y] = spectrum[y * self.spectrum_width + x];
            }
            self.column_forward
                .process_with_scratch(&mut scratch.column, &mut scratch.column_scratch);
            for y in 0..self.height {
                spectrum[y * self.spectrum_width + x] = scratch.column[y];
            }
        }
    }

    /// Spectrum back to a real field, including the forward/inverse scaling.
    pub fn inverse(&self, spectrum: &mut [Complex64], field: &mut [f64], scratch: &mut Fft2Scratch) {
        for x in 0..self.spectrum_width {
            for y in 0..self.height {
                scratch.column[y] = spectrum[y * self.spectrum_width + x];
            }
            self.column_inverse
                .process_with_scratch(&mut scratch.column, &mut scratch.column_scratch);
            for y in 0..self.height {
                spectrum[y * self.spectrum_width + x] = scratch.column[y];
            }
        }
        for y in 0..self.height {
            scratch
                .row_spectrum
                .copy_from_slice(&spectrum[y * self.spectrum_width..(y + 1) * self.spectrum_width]);
            // realfft requires the imaginary part of the DC and Nyquist bins to
            // be exactly zero, which round-off can violate after the column pass.
            scratch.row_spectrum[0].im = 0.0;
            if self.width % 2 == 0 {
                let last = self.spectrum_width - 1;
                scratch.row_spectrum[last].im = 0.0;
            }
            self.row_inverse
                .process_with_scratch(
                    &mut scratch.row_spectrum,
                    &mut scratch.row,
                    &mut scratch.row_scratch,
                )
                .expect("row inverse transform");
            let row = &mut field[y * self.width..(y + 1) * self.width];
            for (slot, value) in row.iter_mut().zip(scratch.row.iter()) {
                *slot = *value * self.normalization;
            }
        }
    }
}
