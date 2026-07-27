"use strict";

/*
 * Alien Tank renderer: an always-on underwater stage for one living
 * Flow-Lenia world. Multi-pass WebGL2, no libraries.
 *
 * Pipeline per frame:
 *   1. field pass      - temporal interpolation of the two newest frames,
 *                        gradient lighting, subsurface tint, water-column
 *                        background, optical-flow wake, into HDR (scene +
 *                        emissive via MRT).
 *   2. trail pass      - world-space persistence buffer, decays and gathers
 *                        the emissive pass so motion leaves luminous wakes.
 *   3. merge pass      - scene + trails into one HDR image.
 *   4. bloom chain     - bright-pass, then separable gaussian blur across
 *                        three downsampled mips.
 *   5. composite pass  - merged HDR + bloom, chromatic aberration, animated
 *                        grain, vignette, Reinhard, gamma.
 *
 * Presentation only. It renders pushed frames and never mutates them.
 */
(function installAlienTankRenderer(globalObject) {
  const VERSION = "alien-tank-renderer-v0.1";
  const TRAIL_SIZE = 512;
  const BLOOM_LEVELS = 3;
  const DPR_CAP = 2;

  /*
   * Camera range, in multiples of the fit zoom. cameraScale() multiplies zoom
   * by min(canvas / world), so zoom 1 is by construction the zoom at which the
   * world exactly fills the viewport's smaller axis. The world is a torus, so
   * anything below that frames more than one period and starts repeating.
   */
  const FIT_ZOOM = 1;
  const MAX_ZOOM_FACTOR = 8;

  const VERTEX_SOURCE = `#version 300 es
    in vec2 a_position;
    out vec2 v_screen_uv;

    void main() {
      gl_Position = vec4(a_position, 0.0, 1.0);
      v_screen_uv = vec2(
        a_position.x * 0.5 + 0.5,
        1.0 - (a_position.y * 0.5 + 0.5)
      );
    }
  `;

  const HASH_GLSL = `
    float hash21(vec2 p) {
      p = fract(p * vec2(234.34, 435.345));
      p += dot(p, p + 34.23);
      return fract(p.x * p.y);
    }
  `;

  /*
   * Torus wall shaping, shared by the field and merge passes.
   *
   * The world is periodic, so a creature that swims off the east edge
   * reappears in the west. With the whole period framed that reads as
   * teleporting, and any frame the camera clamp cannot fill would show a
   * second copy of the world beside the first. Both are answered here: the
   * outermost band of each axis dissolves into the water column so content
   * reaches zero exactly at the boundary, and everything past the boundary is
   * water rather than a repeat.
   */
  const WALL_GLSL = `
    const float WALL_BAND = 0.040;
    const float WALL_DEPTH_BAND = 0.135;
    const float WALL_DEPTH_FLOOR = 0.88;

    // 1 well inside the world, 0 at and beyond the boundary. Takes the
    // unwrapped world uv, so it can tell "past the wall" from "wrapped".
    float wall_presence(vec2 raw_uv) {
      vec2 inset = min(raw_uv, vec2(1.0) - raw_uv);
      vec2 fade = smoothstep(vec2(0.0), vec2(WALL_BAND), inset);
      return fade.x * fade.y;
    }

    // Water deepens toward the wall and stays deep past it, so the band and
    // the space beyond it are one gradient instead of two regions meeting at
    // a line. Far weaker and far tighter than the full-frame vignette.
    float wall_depth(vec2 raw_uv) {
      vec2 inset = min(raw_uv, vec2(1.0) - raw_uv);
      vec2 fade = smoothstep(vec2(0.0), vec2(WALL_DEPTH_BAND), inset);
      return mix(WALL_DEPTH_FLOOR, 1.0, fade.x * fade.y);
    }
  `;

  /*
   * Field lighting. Ported from the explorer living microscope renderer and
   * extended with temporal interpolation, subsurface tint, a specular rim,
   * and a water column behind the world (depth gradient, drifting marine
   * snow, volumetric shafts).
   */
  const MAIN_FRAGMENT = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    layout(location = 0) out vec4 out_scene;
    layout(location = 1) out vec4 out_emissive;

    uniform sampler2D u_field_prev;
    uniform sampler2D u_field_curr;
    uniform float u_mix;
    uniform float u_has_prev;
    uniform vec4 u_channel_mask;
    uniform vec2 u_canvas_size;
    uniform vec2 u_world_size;
    uniform vec2 u_camera_center;
    uniform float u_camera_scale;
    uniform float u_density_scale;
    uniform float u_time;
    uniform sampler2D u_trait;
    uniform float u_has_trait;
    uniform float u_trait_strength;

    uniform vec3 u_membrane;
    uniform vec3 u_accent;
    uniform vec3 u_tissue_0;
    uniform vec3 u_tissue_1;
    uniform vec3 u_tissue_2;
    uniform vec3 u_tissue_3;
    uniform vec3 u_haze;
    uniform vec3 u_sss;
    uniform vec3 u_bg_deep;
    uniform vec3 u_bg_shallow;
    uniform vec3 u_shaft;

    ${HASH_GLSL}
    ${WALL_GLSL}

    // A perceptual ramp for the heritable value: cool violet at the low bound
    // through teal and gold to warm crimson at the high bound. Monotone in
    // lightness so a lineage reads as a distinct body, not a texture.
    vec3 trait_ramp(float t) {
      float x = clamp(t, 0.0, 1.0);
      vec3 low    = vec3(0.35, 0.22, 0.95);
      vec3 midlow = vec3(0.10, 0.80, 0.85);
      vec3 midhigh= vec3(0.95, 0.78, 0.25);
      vec3 high   = vec3(1.00, 0.20, 0.35);
      vec3 a = mix(low, midlow, smoothstep(0.0, 0.36, x));
      vec3 b = mix(a, midhigh, smoothstep(0.30, 0.70, x));
      return mix(b, high, smoothstep(0.64, 1.0, x));
    }

    vec4 fields_at(vec2 uv) {
      vec4 a = texture(u_field_prev, fract(uv));
      vec4 b = texture(u_field_curr, fract(uv));
      return mix(a, b, u_mix) * (u_density_scale * u_channel_mask);
    }

    float density_at(vec2 uv) {
      return dot(fields_at(uv), vec4(1.0));
    }

    float prev_density_at(vec2 uv) {
      return dot(texture(u_field_prev, fract(uv)) * (u_density_scale * u_channel_mask), vec4(1.0));
    }

    float curr_density_at(vec2 uv) {
      return dot(texture(u_field_curr, fract(uv)) * (u_density_scale * u_channel_mask), vec4(1.0));
    }

    float snow_layer(vec2 suv, float scale, float speed, float gate, float seed) {
      float aspect = u_canvas_size.x / max(u_canvas_size.y, 1.0);
      vec2 p = suv * vec2(scale * aspect, scale);
      p.y += u_time * speed * scale;
      p.x += 0.35 * sin(u_time * 0.11 + p.y * 0.37 + seed * 17.0);
      vec2 cell = floor(p);
      vec2 f = fract(p);
      float rnd = hash21(cell + seed * 31.7);
      vec2 dot_pos = vec2(
        hash21(cell + seed * 11.3 + 7.1),
        hash21(cell + seed * 5.9 + 3.7)
      );
      float d = length(f - dot_pos);
      float twinkle = 0.55 + 0.45 * sin(u_time * (0.4 + rnd * 0.9) + rnd * 41.0);
      return smoothstep(0.16, 0.03, d) * step(gate, rnd) * twinkle;
    }

    vec3 background(vec2 suv, float body_mask) {
      float grad = smoothstep(-0.2, 1.2, suv.y);
      vec3 bg = mix(u_bg_deep, u_bg_shallow, grad * 0.60 + 0.08);

      float swell = sin(suv.x * 2.4 + u_time * 0.045)
                  * sin(suv.y * 3.1 - u_time * 0.032);
      bg += u_bg_shallow * swell * 0.035;

      float shafts = 0.0;
      float sx = suv.x * 0.92 + suv.y * 0.38;
      shafts += pow(max(0.0, sin(sx * 7.0 + u_time * 0.023)), 4.0) * 0.55;
      shafts += pow(max(0.0, sin(sx * 13.0 - u_time * 0.017 + 2.2)), 5.0) * 0.35;
      shafts += pow(max(0.0, sin(sx * 21.0 + u_time * 0.031 + 4.7)), 6.0) * 0.22;
      float top_light = smoothstep(0.15, 1.05, suv.y);
      bg += u_shaft * shafts * top_light * 0.05;

      float snow = snow_layer(suv, 30.0, 0.010, 0.90, 1.0) * 0.055
                 + snow_layer(suv, 55.0, 0.005, 0.94, 2.0) * 0.034;
      bg += vec3(0.72, 0.83, 0.88) * snow;

      return bg * (1.0 - body_mask * 0.9);
    }

    void main() {
      vec2 screen_px = v_screen_uv * u_canvas_size;
      // Unwrapped world position first. The camera clamp keeps this inside one
      // period, so the fract() below is a no-op everywhere except exactly on
      // the far edge, where it wraps to the identical torus sample. Whatever
      // the clamp cannot contain is water, and wall_presence says which.
      vec2 world_raw =
        u_camera_center
        + (screen_px - u_canvas_size * 0.5)
          / max(u_camera_scale * u_world_size, vec2(0.0001));
      float wall = wall_presence(world_raw);
      float depth_shade = wall_depth(world_raw);
      if (wall <= 0.0) {
        // Outside the single period: plain water column. Skipping the field
        // work matters, since at fit zoom a wide frame is mostly water.
        out_scene = vec4(background(v_screen_uv, 0.0) * depth_shade, 1.0);
        out_emissive = vec4(0.0, 0.0, 0.0, 1.0);
        return;
      }
      vec2 world_uv = fract(world_raw);
      vec2 texel = 1.0 / u_world_size;

      vec4 fields = fields_at(world_uv);
      float center = dot(fields, vec4(1.0));
      float east = density_at(world_uv + vec2(texel.x, 0.0));
      float west = density_at(world_uv - vec2(texel.x, 0.0));
      float south = density_at(world_uv + vec2(0.0, texel.y));
      float north = density_at(world_uv - vec2(0.0, texel.y));

      vec2 gradient = vec2(east - west, south - north);
      float grad_len = length(gradient);
      float edge = smoothstep(0.030, 0.28, grad_len);
      float rim_line = smoothstep(0.020, 0.10, grad_len)
                     * (1.0 - smoothstep(0.15, 0.55, center));
      float body = smoothstep(0.018, 0.42, center);
      float inner = smoothstep(0.10, 0.72, center);
      float curvature = abs(east + west + south + north - 4.0 * center);

      vec4 chroma = fields * fields;
      float chroma_total = max(dot(chroma, vec4(1.0)), 0.000001);
      vec3 tissue_hue = (
        chroma.r * u_tissue_0
        + chroma.g * u_tissue_1
        + chroma.b * u_tissue_2
        + chroma.a * u_tissue_3
      ) / chroma_total;

      // Lineage colour. The plane carries the heritable value each cell's
      // matter holds, normalised against its declared bounds, so a hue means
      // the same value for the life of the world rather than drifting as the
      // population does. This is a display mapping, not pigment: the trait
      // changes how matter moves, never how it looks to the simulation.
      if (u_trait_strength > 0.0 && u_has_trait > 0.5) {
        float carried = texture(u_trait, fract(world_uv)).r;
        vec3 lineage = trait_ramp(carried);
        tissue_hue = mix(tissue_hue, lineage, u_trait_strength);
      }
      vec3 tissue = tissue_hue * (1.0 - exp(-center * 1.65));

      vec3 normal = normalize(vec3(-gradient * 4.2, 0.48));
      vec3 light_direction = normalize(vec3(
        -0.45 + 0.06 * sin(u_time * 0.043),
        -0.72 + 0.05 * sin(u_time * 0.037 + 2.0),
        0.82
      ));
      float diffuse = 0.38 + 0.72 * max(0.0, dot(normal, light_direction));
      float rim = pow(1.0 - max(0.0, normal.z), 1.5);
      vec3 half_vec = normalize(light_direction + vec3(0.0, 0.0, 1.0));
      float spec = pow(max(0.0, dot(normal, half_vec)), 26.0);

      float near_blur = 0.0;
      near_blur += density_at(world_uv + vec2(texel.x * 2.0, 0.0));
      near_blur += density_at(world_uv - vec2(texel.x * 2.0, 0.0));
      near_blur += density_at(world_uv + vec2(0.0, texel.y * 2.0));
      near_blur += density_at(world_uv - vec2(0.0, texel.y * 2.0));
      near_blur *= 0.25;

      float far_blur = 0.0;
      far_blur += density_at(world_uv + vec2(texel.x * 7.0, texel.y * 3.0));
      far_blur += density_at(world_uv + vec2(-texel.x * 7.0, texel.y * 3.0));
      far_blur += density_at(world_uv + vec2(texel.x * 4.0, -texel.y * 7.0));
      far_blur += density_at(world_uv + vec2(-texel.x * 4.0, -texel.y * 7.0));
      far_blur *= 0.25;

      float deep_blur = 0.0;
      deep_blur += density_at(world_uv + vec2(11.0, 3.0) * texel);
      deep_blur += density_at(world_uv + vec2(-11.0, -3.0) * texel);
      deep_blur += density_at(world_uv + vec2(4.0, 11.0) * texel);
      deep_blur += density_at(world_uv + vec2(-4.0, -11.0) * texel);
      deep_blur += density_at(world_uv + vec2(8.0, -8.0) * texel);
      deep_blur += density_at(world_uv + vec2(-8.0, 8.0) * texel);
      deep_blur *= 0.1666667;
      float subsurface = smoothstep(0.10, 0.62, deep_blur) * (0.25 + 0.75 * inner);

      // One-step optical flow, comparing the two raw (unmixed) frames.
      float raw_curr = curr_density_at(world_uv);
      float raw_prev = prev_density_at(world_uv);
      float temporal_delta = raw_curr - raw_prev;
      float gradient_energy = dot(gradient, gradient) + 0.0004;
      vec2 normal_flow = clamp(
        -temporal_delta * gradient / gradient_energy,
        vec2(-2.0),
        vec2(2.0)
      );
      float prev_along_flow = prev_density_at(world_uv - normal_flow * texel * 1.8);
      float arriving = smoothstep(0.004, 0.10, max(temporal_delta, 0.0)) * u_has_prev;
      float receding = smoothstep(0.004, 0.10, max(-temporal_delta, 0.0)) * u_has_prev;
      float wake = smoothstep(0.006, 0.14, max(prev_along_flow - raw_curr, 0.0)) * u_has_prev;

      vec3 life = tissue * diffuse * (0.24 + 0.48 * body);
      float outer_edge = edge * (1.0 - smoothstep(0.28, 0.74, center));
      life += u_membrane * outer_edge * (0.30 + 0.34 * rim);
      life += u_membrane * rim_line * spec * 1.1;
      life += u_accent * smoothstep(0.030, 0.22, curvature) * inner * 0.30;
      life += u_sss * subsurface * 0.26;
      life += u_membrane * smoothstep(0.035, 0.30, near_blur) * (1.0 - body) * 0.10;
      life += u_haze * smoothstep(0.055, 0.24, far_blur) * (1.0 - body) * 0.012;
      life += u_membrane * arriving * (0.10 + 0.12 * edge);
      life += u_accent * receding * 0.06;
      life += u_haze * wake * (1.0 - 0.55 * body) * 0.16;

      vec3 emissive = u_membrane * (arriving * 0.85 + wake * 0.40)
                    + u_accent * receding * 0.40
                    + u_membrane * rim_line * spec * 0.30
                    + u_sss * subsurface * 0.05;

      // Everything the world contributes fades across the wall band, so a seam
      // crossing dissolves into the water instead of snapping across it. At
      // wall 0 this is exactly the water the region beyond the wall shows.
      vec3 color = background(v_screen_uv, body * wall) * depth_shade + life * wall;

      out_scene = vec4(color, 1.0);
      out_emissive = vec4(emissive * wall, 1.0);
    }
  `;

  /*
   * World-space persistence. The buffer is indexed by world uv, so wakes
   * stay glued to the world while the camera drifts. Emissive energy is
   * gathered from the screen-space emissive attachment through the inverse
   * camera transform.
   */
  const TRAIL_FRAGMENT = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    out vec4 out_trail;

    uniform sampler2D u_trail_prev;
    uniform sampler2D u_emissive;
    uniform vec2 u_camera_center;
    uniform float u_camera_scale;
    uniform vec2 u_canvas_size;
    uniform vec2 u_world_size;
    uniform vec2 u_trail_size;
    uniform float u_decay;
    uniform float u_gain;

    void main() {
      vec2 world_uv = vec2(v_screen_uv.x, 1.0 - v_screen_uv.y);
      vec2 ttexel = 1.0 / u_trail_size;

      vec3 old = texture(u_trail_prev, world_uv).rgb * 0.40;
      old += texture(u_trail_prev, world_uv + vec2(ttexel.x, 0.0)).rgb * 0.15;
      old += texture(u_trail_prev, world_uv - vec2(ttexel.x, 0.0)).rgb * 0.15;
      old += texture(u_trail_prev, world_uv + vec2(0.0, ttexel.y)).rgb * 0.15;
      old += texture(u_trail_prev, world_uv - vec2(0.0, ttexel.y)).rgb * 0.15;

      vec2 delta = world_uv - u_camera_center;
      delta = fract(delta + 0.5) - 0.5;
      vec2 screen_px = delta * (u_camera_scale * u_world_size) + u_canvas_size * 0.5;
      vec2 screen_uv = screen_px / u_canvas_size;
      float visible = step(0.0, screen_uv.x) * step(screen_uv.x, 1.0)
                    * step(0.0, screen_uv.y) * step(screen_uv.y, 1.0);
      vec3 emit = texture(u_emissive, vec2(screen_uv.x, 1.0 - screen_uv.y)).rgb * visible;

      out_trail = vec4(old * u_decay + emit * u_gain, 1.0);
    }
  `;

  const MERGE_FRAGMENT = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    out vec4 out_color;

    uniform sampler2D u_scene;
    uniform sampler2D u_trail;
    uniform float u_trail_gain;
    uniform vec2 u_canvas_size;
    uniform vec2 u_world_size;
    uniform vec2 u_camera_center;
    uniform float u_camera_scale;

    ${WALL_GLSL}

    void main() {
      vec2 tuv = vec2(v_screen_uv.x, 1.0 - v_screen_uv.y);
      vec3 color = texture(u_scene, tuv).rgb;
      vec2 world_raw =
        u_camera_center
        + (v_screen_uv * u_canvas_size - u_canvas_size * 0.5)
          / max(u_camera_scale * u_world_size, vec2(0.0001));
      // Trails are indexed by world uv, so without the same wall mask the
      // field pass uses they would tile into the water beside the world.
      color += texture(u_trail, fract(world_raw)).rgb
             * u_trail_gain * wall_presence(world_raw);
      out_color = vec4(color, 1.0);
    }
  `;

  const BRIGHT_FRAGMENT = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    out vec4 out_color;

    uniform sampler2D u_src;
    uniform float u_threshold;

    void main() {
      vec2 tuv = vec2(v_screen_uv.x, 1.0 - v_screen_uv.y);
      vec3 c = texture(u_src, tuv).rgb;
      float luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
      float knee = 0.45;
      float soft = clamp(luma - u_threshold + knee, 0.0, 2.0 * knee);
      soft = soft * soft / (4.0 * knee);
      float weight = max(soft, luma - u_threshold) / max(luma, 0.0001);
      out_color = vec4(c * clamp(weight, 0.0, 1.0), 1.0);
    }
  `;

  const BLUR_FRAGMENT = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    out vec4 out_color;

    uniform sampler2D u_src;
    uniform vec2 u_dir;

    void main() {
      vec2 tuv = vec2(v_screen_uv.x, 1.0 - v_screen_uv.y);
      vec3 c = texture(u_src, tuv).rgb * 0.2270270270;
      c += texture(u_src, tuv + u_dir * 1.3846153846).rgb * 0.3162162162;
      c += texture(u_src, tuv - u_dir * 1.3846153846).rgb * 0.3162162162;
      c += texture(u_src, tuv + u_dir * 3.2307692308).rgb * 0.0702702703;
      c += texture(u_src, tuv - u_dir * 3.2307692308).rgb * 0.0702702703;
      out_color = vec4(c, 1.0);
    }
  `;

  const COMPOSITE_FRAGMENT = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    out vec4 out_color;

    uniform sampler2D u_merged;
    uniform sampler2D u_bloom_0;
    uniform sampler2D u_bloom_1;
    uniform sampler2D u_bloom_2;
    uniform vec2 u_canvas_size;
    uniform float u_exposure;
    uniform float u_bloom_strength;
    uniform float u_time;
    uniform float u_grain;
    uniform float u_aberration;

    ${HASH_GLSL}

    void main() {
      vec2 suv = v_screen_uv;
      vec2 tuv = vec2(suv.x, 1.0 - suv.y);

      vec2 radial = suv - 0.5;
      float r2 = dot(radial, radial);
      vec2 ca = radial * r2 * u_aberration;

      vec3 color;
      color.r = texture(u_merged, tuv + ca).r;
      color.g = texture(u_merged, tuv).g;
      color.b = texture(u_merged, tuv - ca).b;

      vec3 bloom = texture(u_bloom_0, tuv).rgb * 0.45
                 + texture(u_bloom_1, tuv).rgb * 0.70
                 + texture(u_bloom_2, tuv).rgb * 0.95;
      color += bloom * u_bloom_strength;

      float vignette_distance = distance(suv, vec2(0.5));
      float vignette = 1.0 - smoothstep(0.30, 0.82, vignette_distance);
      color *= 0.50 + 0.50 * vignette;

      color *= u_exposure;
      color = vec3(1.0) - exp(-color * 1.06);

      float luma = dot(color, vec3(0.2126, 0.7152, 0.0722));
      float grain = hash21(
        suv * u_canvas_size
        + vec2(fract(u_time * 13.7) * 431.0, fract(u_time * 7.3) * 271.0)
      ) - 0.5;
      color += grain * u_grain * (1.0 - luma * 0.6);

      color = pow(max(color, vec3(0.0)), vec3(1.0 / 2.2));
      out_color = vec4(color, 1.0);
    }
  `;

  const PALETTES = {
    aurora: {
      label: "Aurora",
      membrane: "#0fd6f0",
      accent: "#ff1f6e",
      tissue: ["#2ee6c8", "#ff2f70", "#ffb02e", "#7a5cff"],
      haze: "#033b40",
      sss: "#ff7a2e",
      bgDeep: "#020608",
      bgShallow: "#0a2e38",
      shaft: "#0f4a55",
    },
    abyss: {
      label: "Abyss",
      membrane: "#5f7cff",
      accent: "#b04dff",
      tissue: ["#3fa0ff", "#7a4dff", "#2ee6c8", "#b04dff"],
      haze: "#0a1030",
      sss: "#8fb8ff",
      bgDeep: "#01030a",
      bgShallow: "#0d1836",
      shaft: "#1c3a6e",
    },
    ember: {
      label: "Ember",
      membrane: "#ffb03a",
      accent: "#ff4a2e",
      tissue: ["#ffcf6e", "#ff6a3a", "#c22e4a", "#ff8a5a"],
      haze: "#38160a",
      sss: "#ff8a3a",
      bgDeep: "#060302",
      bgShallow: "#241108",
      shaft: "#6e3413",
    },
    chlorophyll: {
      label: "Chlorophyll",
      membrane: "#b8ff2e",
      accent: "#ffd23a",
      tissue: ["#5aff7a", "#d6ff3a", "#ffb02e", "#3ad6c8"],
      haze: "#0f2e14",
      sss: "#ffe23a",
      bgDeep: "#020802",
      bgShallow: "#0e2a0c",
      shaft: "#2a5a1a",
    },
  };

  const PALETTE_UNIFORM_KEYS = [
    ["membrane", "u_membrane"],
    ["accent", "u_accent"],
    ["haze", "u_haze"],
    ["sss", "u_sss"],
    ["bgDeep", "u_bg_deep"],
    ["bgShallow", "u_bg_shallow"],
    ["shaft", "u_shaft"],
  ];

  function hexToRgb(hex) {
    const value = parseInt(hex.slice(1), 16);
    return [
      ((value >> 16) & 255) / 255,
      ((value >> 8) & 255) / 255,
      (value & 255) / 255,
    ];
  }

  function paletteVectors(palette) {
    const vectors = {};
    for (const [key] of PALETTE_UNIFORM_KEYS) {
      vectors[key] = hexToRgb(palette[key]);
    }
    vectors.tissue = palette.tissue.map(hexToRgb);
    while (vectors.tissue.length < 4) {
      vectors.tissue.push(vectors.tissue[vectors.tissue.length - 1]);
    }
    return vectors;
  }

  function mixVec3(a, b, t) {
    return [
      a[0] + (b[0] - a[0]) * t,
      a[1] + (b[1] - a[1]) * t,
      a[2] + (b[2] - a[2]) * t,
    ];
  }

  /*
   * Keep the visible span on one axis inside a single world period. When the
   * frame is wider than the world on that axis there is nowhere to pan to, so
   * the world is centred and the surplus stays water.
   */
  function clampAxis(center, extent) {
    if (!Number.isFinite(center) || extent >= 1) return 0.5;
    const half = extent * 0.5;
    return Math.min(1 - half, Math.max(half, center));
  }

  function compileShader(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      const detail = gl.getShaderInfoLog(shader) || "unknown shader error";
      gl.deleteShader(shader);
      throw new Error(`Alien tank shader rejected: ${detail}`);
    }
    return shader;
  }

  function createProgram(gl, fragmentSource) {
    const vertex = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SOURCE);
    const fragment = compileShader(gl, gl.FRAGMENT_SHADER, fragmentSource);
    const program = gl.createProgram();
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      const detail = gl.getProgramInfoLog(program) || "unknown link error";
      gl.deleteProgram(program);
      throw new Error(`Alien tank program rejected: ${detail}`);
    }
    const uniforms = {};
    const count = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS);
    for (let index = 0; index < count; index += 1) {
      const info = gl.getActiveUniform(program, index);
      if (info) uniforms[info.name] = gl.getUniformLocation(program, info.name);
    }
    return { program, uniforms };
  }

  class AlienTankRenderer {
    constructor(canvas) {
      if (!canvas || typeof canvas.getContext !== "function") {
        throw new Error("AlienTankRenderer needs a canvas element");
      }
      this.canvas = canvas;
      this.version = VERSION;
      this.lost = false;
      this.gl = null;
      this.ready = false;

      // CPU-side state, survives context loss.
      this.worldWidth = 0;
      this.worldHeight = 0;
      this.worldChannels = 0;
      this.densityScale = 1;
      this.frameBytesPrev = null;
      this.frameBytesCurr = null;
      this.lastStep = 0;
      this.lastSeq = 0;
      this.pushTimeMs = 0;
      this.prevPushTimeMs = 0;
      this.frameIntervalMs = 1000 / 30;
      this.hasFrames = false;
      this.cameraBase = { x: 0.5, y: 0.5, zoom: FIT_ZOOM };
      this.exposure = 1.0;
      this.bloomStrength = 0.9;
      this.trailDecay = 0.9;
      this.paletteName = "aurora";
      this.paletteFrom = paletteVectors(PALETTES.aurora);
      this.paletteTarget = paletteVectors(PALETTES.aurora);
      this.paletteBlendStart = -10;
      this.wallSeconds = 0;
      this.ambientSeconds = 0;
      this.lastRenderMs = 0;
      this.reducedMotion = false;

      this.motionQuery = globalObject.matchMedia
        ? globalObject.matchMedia("(prefers-reduced-motion: reduce)")
        : null;
      if (this.motionQuery) {
        this.reducedMotion = this.motionQuery.matches;
        const onMotionChange = (event) => {
          this.reducedMotion = event.matches;
        };
        if (this.motionQuery.addEventListener) {
          this.motionQuery.addEventListener("change", onMotionChange);
        }
      }

      this.onContextLost = (event) => {
        event.preventDefault();
        this.lost = true;
        this.ready = false;
      };
      this.onContextRestored = () => {
        this.lost = false;
        this.initGl();
        this.reuploadFrames();
      };
      canvas.addEventListener("webglcontextlost", this.onContextLost);
      canvas.addEventListener("webglcontextrestored", this.onContextRestored);

      this.initGl();
    }

    get paletteNames() {
      return Object.keys(PALETTES);
    }

    paletteLabel(name) {
      return PALETTES[name] ? PALETTES[name].label : name;
    }

    paletteGradient(name) {
      const palette = PALETTES[name];
      if (!palette) return "#000";
      return `linear-gradient(120deg, ${palette.membrane}, ${palette.accent} 55%, ${palette.sss})`;
    }

    initGl() {
      const canvas = this.canvas;
      const gl = canvas.getContext("webgl2", {
        alpha: false,
        antialias: false,
        depth: false,
        desynchronized: true,
        preserveDrawingBuffer: true,
      });
      if (!gl) {
        throw new Error(
          "Alien tank cannot start: this browser refused a WebGL2 context. " +
          "The tank needs WebGL2 with float render targets."
        );
      }
      this.gl = gl;
      this.floatTargets = Boolean(gl.getExtension("EXT_color_buffer_float"));

      this.progMain = createProgram(gl, MAIN_FRAGMENT);
      this.progTrail = createProgram(gl, TRAIL_FRAGMENT);
      this.progMerge = createProgram(gl, MERGE_FRAGMENT);
      this.progBright = createProgram(gl, BRIGHT_FRAGMENT);
      this.progBlur = createProgram(gl, BLUR_FRAGMENT);
      this.progComposite = createProgram(gl, COMPOSITE_FRAGMENT);

      this.vao = gl.createVertexArray();
      gl.bindVertexArray(this.vao);
      const position = gl.getAttribLocation(this.progMain.program, "a_position");
      const buffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(
        gl.ARRAY_BUFFER,
        new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
        gl.STATIC_DRAW
      );
      gl.enableVertexAttribArray(position);
      gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.disable(gl.BLEND);
      gl.disable(gl.DEPTH_TEST);

      this.texFieldPrev = this.createFieldTexture();
      this.texFieldCurr = this.createFieldTexture();
      // One plane carrying the heritable value each cell's matter is holding.
      this.texTrait = this.createFieldTexture();
      this.hasTrait = false;
      this.traitStrength = 0.85;
      this.interleaveScratch = null;

      // Screen-space targets, rebuilt on resize.
      this.targetW = 0;
      this.targetH = 0;
      this.sceneTarget = null;
      this.emissiveTarget = null;
      this.mainFbo = null;
      this.mergedTarget = null;
      this.mergedFbo = null;
      this.bloomA = [];
      this.bloomB = [];
      this.bloomFboA = [];
      this.bloomFboB = [];

      // World-space trail ping-pong, fixed size.
      this.trailRead = null;
      this.trailWrite = null;
      this.trailFboRead = null;
      this.trailFboWrite = null;
      this.buildTrailTargets();

      this.resizeTargets(true);
      this.ready = true;
    }

    floatFormat() {
      return this.floatTargets
        ? { internal: this.gl.RGBA16F, type: this.gl.HALF_FLOAT }
        : { internal: this.gl.RGBA8, type: this.gl.UNSIGNED_BYTE };
    }

    createFieldTexture() {
      const gl = this.gl;
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 4, 4, 0, gl.RED, gl.UNSIGNED_BYTE, null);
      return texture;
    }

    createHdrTexture(width, height, wrap) {
      const gl = this.gl;
      const format = this.floatFormat();
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texImage2D(gl.TEXTURE_2D, 0, format.internal, width, height, 0, gl.RGBA, format.type, null);
      return texture;
    }

    createFbo(textures) {
      const gl = this.gl;
      const fbo = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      const buffers = [];
      textures.forEach((texture, index) => {
        gl.framebufferTexture2D(
          gl.FRAMEBUFFER,
          gl.COLOR_ATTACHMENT0 + index,
          gl.TEXTURE_2D,
          texture,
          0
        );
        buffers.push(gl.COLOR_ATTACHMENT0 + index);
      });
      gl.drawBuffers(buffers);
      const complete = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      if (!complete) {
        gl.deleteFramebuffer(fbo);
        throw new Error("Alien tank framebuffer incomplete on this GPU");
      }
      return fbo;
    }

    buildTrailTargets() {
      const gl = this.gl;
      this.trailRead = this.createHdrTexture(TRAIL_SIZE, TRAIL_SIZE, gl.REPEAT);
      this.trailWrite = this.createHdrTexture(TRAIL_SIZE, TRAIL_SIZE, gl.REPEAT);
      this.trailFboRead = this.createFbo([this.trailRead]);
      this.trailFboWrite = this.createFbo([this.trailWrite]);
    }

    deleteTextureAndFbo(texture, fbo) {
      const gl = this.gl;
      if (fbo) gl.deleteFramebuffer(fbo);
      if (texture) gl.deleteTexture(texture);
    }

    resizeTargets(force) {
      const gl = this.gl;
      const dpr = Math.min(globalObject.devicePixelRatio || 1, DPR_CAP);
      const cssWidth = this.canvas.clientWidth || 0;
      const cssHeight = this.canvas.clientHeight || 0;
      const width = Math.max(8, Math.round(cssWidth * dpr));
      const height = Math.max(8, Math.round(cssHeight * dpr));
      if (!force && width === this.targetW && height === this.targetH
          && this.canvas.width === width && this.canvas.height === height) {
        return false;
      }
      this.canvas.width = width;
      this.canvas.height = height;
      this.targetW = width;
      this.targetH = height;

      this.deleteTextureAndFbo(this.sceneTarget, null);
      this.deleteTextureAndFbo(this.emissiveTarget, this.mainFbo);
      this.deleteTextureAndFbo(this.mergedTarget, this.mergedFbo);
      for (let level = 0; level < BLOOM_LEVELS; level += 1) {
        this.deleteTextureAndFbo(this.bloomA[level], this.bloomFboA[level]);
        this.deleteTextureAndFbo(this.bloomB[level], this.bloomFboB[level]);
      }

      this.sceneTarget = this.createHdrTexture(width, height, gl.CLAMP_TO_EDGE);
      this.emissiveTarget = this.createHdrTexture(width, height, gl.CLAMP_TO_EDGE);
      this.mainFbo = this.createFbo([this.sceneTarget, this.emissiveTarget]);
      this.mergedTarget = this.createHdrTexture(width, height, gl.CLAMP_TO_EDGE);
      this.mergedFbo = this.createFbo([this.mergedTarget]);

      this.bloomA = [];
      this.bloomB = [];
      this.bloomFboA = [];
      this.bloomFboB = [];
      for (let level = 0; level < BLOOM_LEVELS; level += 1) {
        const divisor = 2 ** (level + 1);
        const levelW = Math.max(4, width / divisor | 0);
        const levelH = Math.max(4, height / divisor | 0);
        const a = this.createHdrTexture(levelW, levelH, gl.CLAMP_TO_EDGE);
        const b = this.createHdrTexture(levelW, levelH, gl.CLAMP_TO_EDGE);
        this.bloomA.push(a);
        this.bloomB.push(b);
        this.bloomFboA.push(this.createFbo([a]));
        this.bloomFboB.push(this.createFbo([b]));
      }
      return true;
    }

    fieldFormatFor(channels) {
      const gl = this.gl;
      switch (channels) {
        case 1: return { internal: gl.R8, format: gl.RED };
        case 2: return { internal: gl.RG8, format: gl.RG };
        case 3: return { internal: gl.RGB8, format: gl.RGB };
        case 4: return { internal: gl.RGBA8, format: gl.RGBA };
        default: throw new Error(`Alien tank supports 1 to 4 channels, got ${channels}`);
      }
    }

    uploadField(texture, payload) {
      const gl = this.gl;
      const { bytes, channels, height, width } = payload;
      const format = this.fieldFormatFor(channels);
      let data = bytes;
      if (channels > 1) {
        // Contract payload is channel-major planar; GL wants interleaved.
        const plane = width * height;
        const needed = plane * channels;
        if (!this.interleaveScratch || this.interleaveScratch.length !== needed) {
          this.interleaveScratch = new Uint8Array(needed);
        }
        for (let pixel = 0; pixel < plane; pixel += 1) {
          for (let channel = 0; channel < channels; channel += 1) {
            this.interleaveScratch[pixel * channels + channel] = bytes[channel * plane + pixel];
          }
        }
        data = this.interleaveScratch;
      }
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texImage2D(
        gl.TEXTURE_2D, 0, format.internal, width, height, 0,
        format.format, gl.UNSIGNED_BYTE, data
      );
    }

    reuploadFrames() {
      if (!this.frameBytesCurr) return;
      const payload = {
        bytes: this.frameBytesCurr,
        channels: this.worldChannels,
        height: this.worldHeight,
        width: this.worldWidth,
      };
      this.uploadField(this.texFieldCurr, payload);
      if (this.frameBytesPrev) {
        this.uploadField(this.texFieldPrev, {
          ...payload,
          bytes: this.frameBytesPrev,
        });
      }
    }

    pushFrame(payload) {
      if (!payload || !payload.bytes) {
        throw new Error("pushFrame needs { bytes, channels, height, width, step, seq, maxDensity }");
      }
      const channels = Number(payload.channels);
      const height = Number(payload.height);
      const width = Number(payload.width);
      const bytes = payload.bytes instanceof Uint8Array
        ? payload.bytes
        : new Uint8Array(payload.bytes);
      if (bytes.length !== channels * height * width) {
        throw new Error(
          `pushFrame payload size mismatch: got ${bytes.length} bytes, ` +
          `expected ${channels * height * width} for ${channels}x${height}x${width}`
        );
      }
      if (this.lost) return;

      const geometryChanged = channels !== this.worldChannels
        || height !== this.worldHeight
        || width !== this.worldWidth;
      if (geometryChanged) {
        this.worldChannels = channels;
        this.worldHeight = height;
        this.worldWidth = width;
        this.uploadField(this.texFieldPrev, { bytes, channels, height, width });
      } else if (this.frameBytesCurr) {
        this.uploadField(this.texFieldPrev, {
          bytes: this.frameBytesCurr,
          channels,
          height,
          width,
        });
      }
      this.uploadField(this.texFieldCurr, { bytes, channels, height, width });
      if (payload.trait) {
        const trait = payload.trait instanceof Uint8Array
          ? payload.trait
          : new Uint8Array(payload.trait);
        this.uploadField(this.texTrait, { bytes: trait, channels: 1, height, width });
        this.hasTrait = true;
      }

      const now = performance.now();
      if (this.hasFrames) {
        const gap = now - this.pushTimeMs;
        if (gap > 5 && gap < 2000) {
          this.frameIntervalMs = this.frameIntervalMs * 0.72 + gap * 0.28;
        } else if (gap >= 2000) {
          this.frameIntervalMs = Math.min(gap, 2000);
          this.prevPushTimeMs = this.pushTimeMs;
        }
        this.prevPushTimeMs = this.pushTimeMs;
      }
      this.pushTimeMs = now;
      this.hasFrames = true;

      this.frameBytesPrev = this.frameBytesCurr;
      this.frameBytesCurr = bytes;
      this.lastStep = Number(payload.step) || 0;
      this.lastSeq = Number(payload.seq) || 0;
      const maxDensity = Number(payload.maxDensity);
      if (Number.isFinite(maxDensity) && maxDensity > 0) {
        this.densityScale = maxDensity;
      }
    }

    setLineage(strength) {
      const value = Number(strength);
      if (Number.isFinite(value)) {
        this.traitStrength = Math.min(1, Math.max(0, value));
      }
    }

    setPalette(name) {
      if (!PALETTES[name]) {
        console.warn(`Alien tank: unknown palette "${name}", keeping ${this.paletteName}`);
        return;
      }
      if (name === this.paletteName) return;
      this.paletteFrom = this.currentPaletteVectors();
      this.paletteTarget = paletteVectors(PALETTES[name]);
      this.paletteBlendStart = this.wallSeconds;
      this.paletteName = name;
    }

    setExposure(value) {
      const v = Number(value);
      if (Number.isFinite(v)) this.exposure = Math.min(4, Math.max(0.05, v));
    }

    setBloom(value) {
      const v = Number(value);
      if (Number.isFinite(v)) this.bloomStrength = Math.min(3, Math.max(0, v));
    }

    setTrails(value) {
      const v = Number(value);
      if (Number.isFinite(v)) this.trailDecay = Math.min(0.995, Math.max(0, v));
    }

    get fitZoom() {
      return FIT_ZOOM;
    }

    get maxZoom() {
      return FIT_ZOOM * MAX_ZOOM_FACTOR;
    }

    get camera() {
      return { ...this.cameraBase };
    }

    viewportPx() {
      // CSS pixels. Pointer deltas arrive in these, and everything derived
      // below is a ratio, so the device-pixel render targets agree.
      return {
        w: Math.max(1, this.canvas.clientWidth || this.targetW || 1),
        h: Math.max(1, this.canvas.clientHeight || this.targetH || 1),
      };
    }

    /*
     * Fraction of one world period the viewport spans, per axis. Above 1 the
     * frame is wider than the world on that axis and the surplus is water.
     */
    viewExtent(zoom) {
      const view = this.viewportPx();
      const worldW = Math.max(1, this.worldWidth);
      const worldH = Math.max(1, this.worldHeight);
      const perCell = Math.min(view.w / worldW, view.h / worldH)
        * Math.max(0.000001, Number(zoom) || FIT_ZOOM);
      return { x: view.w / (perCell * worldW), y: view.h / (perCell * worldH) };
    }

    /*
     * World uv travelled per CSS pixel of pointer movement. Drag and
     * cursor-anchored zoom both need it, so it lives with the camera instead
     * of being re-derived from grid metadata that can lag the frames.
     */
    uvPerPixel(zoom) {
      const view = this.viewportPx();
      const extent = this.viewExtent(zoom);
      return { x: extent.x / view.w, y: extent.y / view.h };
    }

    /*
     * The one definition of "one period". Every input path goes through this,
     * so no drag, wheel or recentre can frame the world twice.
     */
    clampCamera(camera) {
      const wanted = Number(camera && camera.zoom);
      const zoom = Math.min(
        this.maxZoom,
        Math.max(this.fitZoom, Number.isFinite(wanted) ? wanted : this.fitZoom)
      );
      const extent = this.viewExtent(zoom);
      return {
        x: clampAxis(Number(camera && camera.x), extent.x),
        y: clampAxis(Number(camera && camera.y), extent.y),
        zoom,
      };
    }

    setCamera(camera) {
      if (camera && typeof camera === "object") {
        const next = { ...this.cameraBase };
        if (Number.isFinite(Number(camera.x))) next.x = Number(camera.x);
        if (Number.isFinite(Number(camera.y))) next.y = Number(camera.y);
        if (Number.isFinite(Number(camera.zoom))) next.zoom = Number(camera.zoom);
        this.cameraBase = this.clampCamera(next);
      }
      return this.camera;
    }

    currentPaletteVectors() {
      const duration = 1.4;
      const raw = (this.wallSeconds - this.paletteBlendStart) / duration;
      const t = raw >= 1 ? 1 : raw <= 0 ? 0 : raw * raw * (3 - 2 * raw);
      const from = this.paletteFrom;
      const target = this.paletteTarget;
      const mixed = {};
      for (const [key] of PALETTE_UNIFORM_KEYS) {
        mixed[key] = mixVec3(from[key], target[key], t);
      }
      mixed.tissue = from.tissue.map((a, index) => mixVec3(a, target.tissue[index], t));
      return mixed;
    }

    cameraNow() {
      // Re-clamp the stored camera every frame: a window resize or a change of
      // world size can leave it framing more than one period, and correcting it
      // here is a pull to the nearest legal view rather than a jump.
      const base = this.clampCamera(this.cameraBase);
      this.cameraBase = base;
      const extent = this.viewExtent(base.zoom);
      const damp = this.reducedMotion ? 0.18 : 1;
      const t = this.ambientSeconds;
      // Ambient wander is a fraction of the frame, so it reads the same at
      // every zoom, and it is capped by the slack the clamp leaves. At fit
      // there is no slack, so the default view holds still instead of grinding
      // against the wall.
      const swayX = Math.min(extent.x * 0.013, Math.max(0, 1 - extent.x) * 0.30) * damp;
      const swayY = Math.min(extent.y * 0.013, Math.max(0, 1 - extent.y) * 0.30) * damp;
      const zoomRoom = Math.min(1, Math.max(0, base.zoom / this.fitZoom - 1) * 6);
      const driftX = (Math.sin(t * 0.110) * 0.62 + Math.sin(t * 0.043 + 1.7) * 0.38) * swayX;
      const driftY = (Math.sin(t * 0.083 + 0.6) * 0.60 + Math.sin(t * 0.051 + 3.1) * 0.40) * swayY;
      const breath = 1
        + (Math.sin(t * 0.067 + 1.2) * 0.022 + Math.sin(t * 0.031) * 0.010) * damp * zoomRoom;
      return this.clampCamera({
        x: base.x + driftX,
        y: base.y + driftY,
        zoom: base.zoom * breath,
      });
    }

    cameraScale(camera) {
      const worldW = Math.max(1, this.worldWidth);
      const worldH = Math.max(1, this.worldHeight);
      return Math.min(this.targetW / worldW, this.targetH / worldH) * camera.zoom;
    }

    bindTexture(unit, texture, location) {
      const gl = this.gl;
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.uniform1i(location, unit);
    }

    drawPass(fbo, width, height, prog, setup) {
      const gl = this.gl;
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.viewport(0, 0, width, height);
      gl.useProgram(prog.program);
      setup(prog.uniforms);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }

    render(nowMs) {
      if (!this.ready || this.lost) return;
      const gl = this.gl;
      const now = Number.isFinite(nowMs) ? nowMs : performance.now();
      const dt = this.lastRenderMs ? Math.min(0.25, Math.max(0, (now - this.lastRenderMs) / 1000)) : 0.016;
      this.lastRenderMs = now;
      this.wallSeconds += dt;
      this.ambientSeconds += dt * (this.reducedMotion ? 0.30 : 1);

      this.resizeTargets(false);
      if (!this.sceneTarget) return;
      gl.bindVertexArray(this.vao);

      const camera = this.cameraNow();
      const scale = this.cameraScale(camera);
      const worldW = Math.max(1, this.worldWidth);
      const worldH = Math.max(1, this.worldHeight);
      const mixT = this.hasFrames
        ? Math.min(1, Math.max(0, (now - this.pushTimeMs) / Math.max(8, this.frameIntervalMs)))
        : 1;
      const palette = this.currentPaletteVectors();
      const mask = [0, 0, 0, 0];
      for (let index = 0; index < Math.min(4, this.worldChannels); index += 1) {
        mask[index] = 1;
      }
      const motionDamp = this.reducedMotion ? 0.35 : 1;

      // Pass 1: lit field + emissive.
      this.drawPass(this.mainFbo, this.targetW, this.targetH, this.progMain, (u) => {
        this.bindTexture(0, this.texFieldPrev, u.u_field_prev);
        this.bindTexture(1, this.texFieldCurr, u.u_field_curr);
        gl.uniform1f(u.u_mix, mixT);
        gl.uniform1f(u.u_has_prev, this.frameBytesPrev ? 1 : 0);
        gl.uniform4fv(u.u_channel_mask, mask);
        gl.uniform2f(u.u_canvas_size, this.targetW, this.targetH);
        gl.uniform2f(u.u_world_size, worldW, worldH);
        gl.uniform2f(u.u_camera_center, camera.x, camera.y);
        gl.uniform1f(u.u_camera_scale, scale);
        gl.uniform1f(u.u_density_scale, this.densityScale);
        gl.uniform1f(u.u_time, this.ambientSeconds);
        this.bindTexture(2, this.texTrait, u.u_trait);
        gl.uniform1f(u.u_has_trait, this.hasTrait ? 1 : 0);
        gl.uniform1f(u.u_trait_strength, this.traitStrength);
        for (const [key, uniform] of PALETTE_UNIFORM_KEYS) {
          gl.uniform3fv(u[uniform], palette[key]);
        }
        gl.uniform3fv(u.u_tissue_0, palette.tissue[0]);
        gl.uniform3fv(u.u_tissue_1, palette.tissue[1]);
        gl.uniform3fv(u.u_tissue_2, palette.tissue[2]);
        gl.uniform3fv(u.u_tissue_3, palette.tissue[3]);
      });

      // Pass 2: world-space trails.
      const trailGain = Math.min(0.9, Math.max(0, (this.trailDecay - 0.3) / 0.68) * 0.9);
      this.drawPass(this.trailFboWrite, TRAIL_SIZE, TRAIL_SIZE, this.progTrail, (u) => {
        this.bindTexture(0, this.trailRead, u.u_trail_prev);
        this.bindTexture(1, this.emissiveTarget, u.u_emissive);
        gl.uniform2f(u.u_camera_center, camera.x, camera.y);
        gl.uniform1f(u.u_camera_scale, scale);
        gl.uniform2f(u.u_canvas_size, this.targetW, this.targetH);
        gl.uniform2f(u.u_world_size, worldW, worldH);
        gl.uniform2f(u.u_trail_size, TRAIL_SIZE, TRAIL_SIZE);
        gl.uniform1f(u.u_decay, this.trailDecay);
        gl.uniform1f(u.u_gain, 0.75);
      });
      const swapTex = this.trailRead;
      this.trailRead = this.trailWrite;
      this.trailWrite = swapTex;
      const swapFbo = this.trailFboRead;
      this.trailFboRead = this.trailFboWrite;
      this.trailFboWrite = swapFbo;

      // Pass 3: merge scene + trails.
      this.drawPass(this.mergedFbo, this.targetW, this.targetH, this.progMerge, (u) => {
        this.bindTexture(0, this.sceneTarget, u.u_scene);
        this.bindTexture(1, this.trailRead, u.u_trail);
        gl.uniform1f(u.u_trail_gain, trailGain);
        gl.uniform2f(u.u_canvas_size, this.targetW, this.targetH);
        gl.uniform2f(u.u_world_size, worldW, worldH);
        gl.uniform2f(u.u_camera_center, camera.x, camera.y);
        gl.uniform1f(u.u_camera_scale, scale);
      });

      // Pass 4: bloom chain.
      const threshold = this.floatTargets ? 0.82 : 0.60;
      this.drawPass(this.bloomFboA[0], this.bloomW(0), this.bloomH(0), this.progBright, (u) => {
        this.bindTexture(0, this.mergedTarget, u.u_src);
        gl.uniform1f(u.u_threshold, threshold);
      });
      for (let level = 0; level < BLOOM_LEVELS; level += 1) {
        const source = level === 0 ? this.bloomA[0] : this.bloomA[level - 1];
        this.drawPass(this.bloomFboB[level], this.bloomW(level), this.bloomH(level), this.progBlur, (u) => {
          this.bindTexture(0, source, u.u_src);
          gl.uniform2f(u.u_dir, 1 / this.bloomW(level), 0);
        });
        this.drawPass(this.bloomFboA[level], this.bloomW(level), this.bloomH(level), this.progBlur, (u) => {
          this.bindTexture(0, this.bloomB[level], u.u_src);
          gl.uniform2f(u.u_dir, 0, 1 / this.bloomH(level));
        });
      }

      // Pass 5: composite to screen.
      this.drawPass(null, this.targetW, this.targetH, this.progComposite, (u) => {
        this.bindTexture(0, this.mergedTarget, u.u_merged);
        this.bindTexture(1, this.bloomA[0], u.u_bloom_0);
        this.bindTexture(2, this.bloomA[1], u.u_bloom_1);
        this.bindTexture(3, this.bloomA[2], u.u_bloom_2);
        gl.uniform2f(u.u_canvas_size, this.targetW, this.targetH);
        gl.uniform1f(u.u_exposure, this.exposure);
        gl.uniform1f(u.u_bloom_strength, this.bloomStrength * 0.62);
        gl.uniform1f(u.u_time, this.wallSeconds);
        gl.uniform1f(u.u_grain, 0.028 * motionDamp);
        gl.uniform1f(u.u_aberration, 0.006);
      });
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }

    bloomW(level) {
      return Math.max(4, this.targetW / 2 ** (level + 1) | 0);
    }

    bloomH(level) {
      return Math.max(4, this.targetH / 2 ** (level + 1) | 0);
    }
  }

  globalObject.AlienTankRenderer = AlienTankRenderer;
  globalObject.ALIEN_TANK_RENDERER_VERSION = VERSION;
})(globalThis);
