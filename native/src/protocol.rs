//! The three-method engine surface that localized parameter fields need.
//!
//! `heredity.advance_behavioral_state` drives the engine through
//! `BehavioralTransportEngine`: separate `affinity`, `flow`, and `transport`
//! calls, because it has to modulate the velocity by a per-cell mobility packet
//! between flow and transport. The fused native `step` cannot serve that, so it
//! would silently fall back to NumPy exactly where the speedup matters most.
//!
//! These are the unfused equivalents. `transport_dense` takes a materialised
//! velocity field rather than deriving it, so the caller can scale it first.
//! The sparsity skip is kept: a cell with no matter still contributes nothing.

use rayon::prelude::*;

/// Inclusive offset window that can receive matter.
pub fn live_offsets(temperature: f64) -> (i64, i64) {
    (
        (-0.5 - temperature).floor() as i64 + 1,
        (1.5 + temperature).ceil() as i64 - 1,
    )
}

#[inline(always)]
pub fn wrap(value: i64, size: i64) -> usize {
    let mut v = value % size;
    if v < 0 {
        v += size;
    }
    v as usize
}

/// Periodic Sobel over a whole field, matching `flow_lenia.transport`.
pub fn periodic_sobel(
    field: &[f64],
    height: usize,
    width: usize,
) -> (Vec<f64>, Vec<f64>) {
    let mut gy = vec![0.0f64; height * width];
    let mut gx = vec![0.0f64; height * width];
    let h = height as i64;
    let w = width as i64;
    for y in 0..height {
        let north = wrap(y as i64 - 1, h) * width;
        let here = y * width;
        let south = wrap(y as i64 + 1, h) * width;
        for x in 0..width {
            let west = wrap(x as i64 - 1, w);
            let east = wrap(x as i64 + 1, w);
            let nw = field[north + west];
            let nn = field[north + x];
            let ne = field[north + east];
            let ww = field[here + west];
            let ee = field[here + east];
            let sw = field[south + west];
            let ss = field[south + x];
            let se = field[south + east];
            gy[here + x] = (sw + 2.0 * ss + se - nw - 2.0 * nn - ne) / 8.0;
            gx[here + x] = (ne + 2.0 * ee + se - nw - 2.0 * ww - sw) / 8.0;
        }
    }
    (gy, gx)
}

/// Materialised velocity field, shaped `[channels, 2, height, width]` flat.
pub fn flow_dense(
    fields: &[f64],
    affinity: &[f64],
    channels: usize,
    height: usize,
    width: usize,
    concentration_threshold: f64,
    concentration_power: f64,
) -> Vec<f64> {
    let cells = height * width;
    let mut total = vec![0.0f64; cells];
    for channel in 0..channels {
        let slice = &fields[channel * cells..(channel + 1) * cells];
        for (slot, value) in total.iter_mut().zip(slice.iter()) {
            *slot += *value;
        }
    }
    let alpha: Vec<f64> = total
        .iter()
        .map(|value| (value / concentration_threshold).powf(concentration_power).clamp(0.0, 1.0))
        .collect();
    let (crowd_y, crowd_x) = periodic_sobel(&total, height, width);

    let mut velocity = vec![0.0f64; channels * 2 * cells];
    velocity
        .par_chunks_mut(2 * cells)
        .enumerate()
        .for_each(|(channel, slot)| {
            let (aff_y, aff_x) = periodic_sobel(
                &affinity[channel * cells..(channel + 1) * cells],
                height,
                width,
            );
            for index in 0..cells {
                let a = alpha[index];
                slot[index] = (1.0 - a) * aff_y[index] - a * crowd_y[index];
                slot[cells + index] = (1.0 - a) * aff_x[index] - a * crowd_x[index];
            }
        });
    velocity
}

/// Scatter transport against a supplied velocity field.
pub fn transport_dense(
    fields: &[f64],
    velocity: &[f64],
    channels: usize,
    height: usize,
    width: usize,
    time_step: f64,
    temperature: f64,
) -> Vec<f64> {
    let cells = height * width;
    let square_area = (2.0 * temperature) * (2.0 * temperature);
    let (low, high) = live_offsets(temperature);
    let h = height as i64;
    let w = width as i64;

    let partials: Vec<Vec<f64>> = (0..channels)
        .into_par_iter()
        .map(|channel| {
            let mut out = vec![0.0f64; cells];
            let matter = &fields[channel * cells..(channel + 1) * cells];
            let vy = &velocity[channel * 2 * cells..channel * 2 * cells + cells];
            let vx = &velocity[channel * 2 * cells + cells..(channel + 1) * 2 * cells];
            for y in 0..height {
                for x in 0..width {
                    let index = y * width + x;
                    let mass = matter[index];
                    if mass == 0.0 {
                        continue;
                    }
                    let target_y = y as f64 + time_step * vy[index];
                    let target_x = x as f64 + time_step * vx[index];
                    let base_y = target_y.floor();
                    let base_x = target_x.floor();
                    let scaled = mass / square_area;

                    for offset_y in low..=high {
                        let destination_y = base_y + offset_y as f64;
                        let overlap_y = (target_y + temperature).min(destination_y + 0.5)
                            - (target_y - temperature).max(destination_y - 0.5);
                        if overlap_y <= 0.0 {
                            continue;
                        }
                        let row = wrap(destination_y as i64, h) * width;
                        let row_weight = scaled * overlap_y;
                        for offset_x in low..=high {
                            let destination_x = base_x + offset_x as f64;
                            let overlap_x = (target_x + temperature).min(destination_x + 0.5)
                                - (target_x - temperature).max(destination_x - 0.5);
                            if overlap_x <= 0.0 {
                                continue;
                            }
                            out[row + wrap(destination_x as i64, w)] += row_weight * overlap_x;
                        }
                    }
                }
            }
            out
        })
        .collect();

    let mut result = vec![0.0f64; channels * cells];
    for (channel, partial) in partials.into_iter().enumerate() {
        result[channel * cells..(channel + 1) * cells].copy_from_slice(&partial);
    }
    result
}
