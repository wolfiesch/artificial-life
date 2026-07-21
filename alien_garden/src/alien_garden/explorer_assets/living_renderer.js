"use strict";

/*
 * Presentation-only WebGL renderer for saved Alien Garden fields.
 *
 * The renderer receives immutable matter/resource arrays from app.js. It derives
 * light, edge, curvature, and haze for display, but never writes simulation data.
 */
(function installLivingMicroscopeRenderer(globalObject) {
  const VERSION = "living-microscope-webgl-v0.2";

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

  const FRAGMENT_SOURCE = `#version 300 es
    precision highp float;

    in vec2 v_screen_uv;
    out vec4 out_color;

    uniform sampler2D u_matter;
    uniform sampler2D u_previous;
    uniform sampler2D u_resource;
    uniform vec2 u_canvas_size;
    uniform vec2 u_world_size;
    uniform vec2 u_camera_center;
    uniform float u_camera_scale;
    uniform float u_density_scale;
    uniform float u_exposure;
    uniform float u_resource_opacity;
    uniform float u_show_resource;
    uniform float u_show_grid;
    uniform float u_has_previous;
    uniform float u_motion_strength;
    uniform vec4 u_channel_gain;
    uniform vec3 u_palette_0;
    uniform vec3 u_palette_1;
    uniform vec3 u_palette_2;
    uniform vec3 u_palette_3;

    vec4 fields_at(vec2 uv) {
      return texture(u_matter, fract(uv)) * u_density_scale * u_channel_gain;
    }

    float density_at(vec2 uv) {
      return dot(fields_at(uv), vec4(1.0));
    }

    float previous_density_at(vec2 uv) {
      vec4 previous = texture(u_previous, fract(uv))
        * u_density_scale * u_channel_gain;
      return dot(previous, vec4(1.0));
    }

    void main() {
      vec2 screen_px = v_screen_uv * u_canvas_size;
      vec2 world_uv = fract(
        u_camera_center
        + (screen_px - u_canvas_size * 0.5)
          / max(u_camera_scale * u_world_size, vec2(0.00001))
      );
      vec2 texel = 1.0 / u_world_size;

      vec4 fields = fields_at(world_uv) * u_exposure;
      float center = dot(fields, vec4(1.0));
      float east = density_at(world_uv + vec2(texel.x, 0.0)) * u_exposure;
      float west = density_at(world_uv - vec2(texel.x, 0.0)) * u_exposure;
      float south = density_at(world_uv + vec2(0.0, texel.y)) * u_exposure;
      float north = density_at(world_uv - vec2(0.0, texel.y)) * u_exposure;

      vec2 gradient = vec2(east - west, south - north);
      float edge = smoothstep(0.030, 0.28, length(gradient));
      float body = smoothstep(0.018, 0.42, center);
      float inner = smoothstep(0.10, 0.72, center);
      float curvature = abs(east + west + south + north - 4.0 * center);

      vec4 chroma = fields * fields;
      float chroma_total = max(dot(chroma, vec4(1.0)), 0.000001);
      vec3 tissue_hue = (
        chroma.r * u_palette_0
        + chroma.g * u_palette_1
        + chroma.b * u_palette_2
        + chroma.a * u_palette_3
      ) / chroma_total;
      vec3 tissue = tissue_hue * (1.0 - exp(-center * 1.65));

      vec3 normal = normalize(vec3(-gradient * 4.2, 0.48));
      vec3 light_direction = normalize(vec3(-0.45, -0.72, 0.82));
      float diffuse = 0.38 + 0.72 * max(0.0, dot(normal, light_direction));
      float rim = pow(1.0 - max(0.0, normal.z), 1.5);

      float near_blur = 0.0;
      near_blur += density_at(world_uv + vec2(texel.x * 2.0, 0.0));
      near_blur += density_at(world_uv - vec2(texel.x * 2.0, 0.0));
      near_blur += density_at(world_uv + vec2(0.0, texel.y * 2.0));
      near_blur += density_at(world_uv - vec2(0.0, texel.y * 2.0));
      near_blur *= 0.25 * u_exposure;

      float far_blur = 0.0;
      far_blur += density_at(world_uv + vec2(texel.x * 7.0, texel.y * 3.0));
      far_blur += density_at(world_uv + vec2(-texel.x * 7.0, texel.y * 3.0));
      far_blur += density_at(world_uv + vec2(texel.x * 4.0, -texel.y * 7.0));
      far_blur += density_at(world_uv + vec2(-texel.x * 4.0, -texel.y * 7.0));
      far_blur *= 0.25 * u_exposure;

      vec3 cyan_membrane = vec3(0.06, 0.84, 0.94);
      vec3 magenta_tissue = vec3(1.00, 0.12, 0.43);
      vec3 teal_haze = vec3(0.01, 0.22, 0.25);

      // A one-step optical-flow approximation. These traces come only from
      // differences between adjacent saved simulation checkpoints.
      float previous_center = previous_density_at(world_uv) * u_exposure;
      float temporal_delta = center - previous_center;
      float gradient_energy = dot(gradient, gradient) + 0.0004;
      vec2 normal_flow = clamp(
        -temporal_delta * gradient / gradient_energy,
        vec2(-2.0),
        vec2(2.0)
      );
      float previous_along_flow = previous_density_at(
        world_uv - normal_flow * texel * 1.8
      ) * u_exposure;
      float arriving = smoothstep(0.004, 0.10, max(temporal_delta, 0.0));
      float receding = smoothstep(0.004, 0.10, max(-temporal_delta, 0.0));
      float wake = smoothstep(
        0.006,
        0.14,
        max(previous_along_flow - center, 0.0)
      );
      float motion_mask = u_has_previous * u_motion_strength;

      vec3 color = vec3(0.002, 0.006, 0.008);
      color += tissue * diffuse * (0.24 + 0.48 * body);
      float outer_edge = edge * (1.0 - smoothstep(0.28, 0.74, center));
      color += cyan_membrane * outer_edge * (0.28 + 0.32 * rim);
      color += magenta_tissue * smoothstep(0.035, 0.26, curvature) * inner * 0.28;
      color += cyan_membrane * smoothstep(0.035, 0.30, near_blur) * (1.0 - body) * 0.09;
      color += teal_haze * smoothstep(0.055, 0.24, far_blur) * (1.0 - body) * 0.008;
      color += cyan_membrane * arriving * motion_mask * (0.08 + 0.10 * edge);
      color += magenta_tissue * receding * motion_mask * 0.055;
      color += teal_haze * wake * motion_mask * (1.0 - 0.55 * body) * 0.14;

      float resource_value = texture(u_resource, world_uv).r * u_show_resource;
      float resource_alpha = clamp(resource_value * u_resource_opacity, 0.0, 1.0);
      color = mix(color, color + vec3(0.02, 0.32, 0.30), resource_alpha * 0.64);

      if (u_show_grid > 0.5) {
        vec2 cell = fract(world_uv * u_world_size);
        vec2 edge_distance = min(cell, 1.0 - cell);
        float line_distance = min(edge_distance.x, edge_distance.y);
        float grid = 1.0 - smoothstep(0.0, max(fwidth(line_distance), 0.018), line_distance);
        color = mix(color, vec3(0.25, 0.70, 0.72), grid * 0.16);
      }

      float vignette_distance = distance(v_screen_uv, vec2(0.5));
      float vignette = 1.0 - smoothstep(0.30, 0.78, vignette_distance);
      color *= 0.52 + 0.48 * vignette;
      color = vec3(1.0) - exp(-color * 1.04);
      color = pow(max(color, vec3(0.0)), vec3(1.0 / 2.2));
      out_color = vec4(color, 1.0);
    }
  `;

  function compileShader(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      const detail = gl.getShaderInfoLog(shader) || "unknown shader error";
      gl.deleteShader(shader);
      throw new Error(`Living renderer shader rejected: ${detail}`);
    }
    return shader;
  }

  function createProgram(gl) {
    const vertex = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SOURCE);
    const fragment = compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SOURCE);
    const program = gl.createProgram();
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      const detail = gl.getProgramInfoLog(program) || "unknown link error";
      gl.deleteProgram(program);
      throw new Error(`Living renderer program rejected: ${detail}`);
    }
    return program;
  }

  function createTexture(gl) {
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    return texture;
  }

  function uniformLocations(gl, program) {
    const names = [
      "u_matter", "u_previous", "u_resource", "u_canvas_size", "u_world_size",
      "u_camera_center", "u_camera_scale", "u_density_scale", "u_exposure",
      "u_resource_opacity", "u_show_resource", "u_show_grid", "u_has_previous",
      "u_motion_strength", "u_channel_gain",
      "u_palette_0", "u_palette_1", "u_palette_2", "u_palette_3",
    ];
    return Object.fromEntries(names.map((name) => [name, gl.getUniformLocation(program, name)]));
  }

  class LivingMicroscopeRenderer {
    constructor(canvas) {
      const gl = canvas.getContext("webgl2", {
        alpha: false,
        antialias: false,
        depth: false,
        desynchronized: true,
        preserveDrawingBuffer: true,
      });
      if (!gl) throw new Error("WebGL2 is unavailable");
      this.canvas = canvas;
      this.gl = gl;
      this.program = createProgram(gl);
      this.uniforms = uniformLocations(gl, this.program);
      this.matterTexture = createTexture(gl);
      this.previousTexture = createTexture(gl);
      this.resourceTexture = createTexture(gl);
      this.lastData = null;
      this.lastPreviousData = null;
      this.worldWidth = 0;
      this.worldHeight = 0;
      this.densityScale = 1;

      const position = gl.getAttribLocation(this.program, "a_position");
      const buffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(
        gl.ARRAY_BUFFER,
        new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]),
        gl.STATIC_DRAW,
      );
      gl.enableVertexAttribArray(position);
      gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.disable(gl.BLEND);
      gl.disable(gl.DEPTH_TEST);
    }

    supportsWorld(world) {
      return Number(world.channels) >= 1 && Number(world.channels) <= 4;
    }

    upload(world, data, previousData) {
      if (!this.supportsWorld(world)) {
        throw new Error("Living renderer supports one to four matter channels");
      }
      const gl = this.gl;
      const width = Number(world.width);
      const height = Number(world.height);
      const plane = width * height;
      const maximumDensity = Math.max(Number(world.maximum_density), 1e-12);
      const packedMatter = new Uint8Array(plane * 4);
      for (let pixel = 0; pixel < plane; pixel += 1) {
        for (let channel = 0; channel < Number(world.channels); channel += 1) {
          const value = Math.max(0, data.matter[channel * plane + pixel]);
          packedMatter[pixel * 4 + channel] = Math.round(Math.min(1, value / maximumDensity) * 255);
        }
      }
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.matterTexture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, packedMatter);

      const previousMatter = new Uint8Array(plane * 4);
      const previous = previousData || data;
      for (let pixel = 0; pixel < plane; pixel += 1) {
        for (let channel = 0; channel < Number(world.channels); channel += 1) {
          const value = Math.max(0, previous.matter[channel * plane + pixel]);
          previousMatter[pixel * 4 + channel] = Math.round(Math.min(1, value / maximumDensity) * 255);
        }
      }
      gl.activeTexture(gl.TEXTURE2);
      gl.bindTexture(gl.TEXTURE_2D, this.previousTexture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, previousMatter);

      const packedResource = new Uint8Array(plane);
      if (data.resource) {
        const maximumResource = Math.max(Number(world.maximum_resource), 1e-12);
        for (let pixel = 0; pixel < plane; pixel += 1) {
          const value = Math.max(0, data.resource[pixel]);
          packedResource[pixel] = Math.round(Math.min(1, value / maximumResource) * 255);
        }
      }
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.resourceTexture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, width, height, 0, gl.RED, gl.UNSIGNED_BYTE, packedResource);

      this.lastData = data;
      this.lastPreviousData = previousData;
      this.worldWidth = width;
      this.worldHeight = height;
      this.densityScale = maximumDensity;
    }

    render({ world, data, previousData, palette, channels, exposure, camera, showResources, resourceOpacity, showGrid, motionStrength }) {
      const gl = this.gl;
      if (this.lastData !== data || this.lastPreviousData !== previousData || this.worldWidth !== Number(world.width) || this.worldHeight !== Number(world.height)) {
        this.upload(world, data, previousData);
      }

      const scale = Math.min(
        this.canvas.width / Number(world.width),
        this.canvas.height / Number(world.height),
      ) * Number(camera.zoom);
      const gains = [0, 0, 0, 0];
      for (let index = 0; index < Math.min(4, channels.length); index += 1) {
        gains[index] = channels[index].enabled ? Number(channels[index].ramp) : 0;
      }
      const colors = [0, 1, 2, 3].map((index) => palette[index % palette.length]);

      gl.viewport(0, 0, this.canvas.width, this.canvas.height);
      gl.useProgram(this.program);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.matterTexture);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.resourceTexture);
      gl.activeTexture(gl.TEXTURE2);
      gl.bindTexture(gl.TEXTURE_2D, this.previousTexture);
      gl.uniform1i(this.uniforms.u_matter, 0);
      gl.uniform1i(this.uniforms.u_resource, 1);
      gl.uniform1i(this.uniforms.u_previous, 2);
      gl.uniform2f(this.uniforms.u_canvas_size, this.canvas.width, this.canvas.height);
      gl.uniform2f(this.uniforms.u_world_size, Number(world.width), Number(world.height));
      gl.uniform2f(this.uniforms.u_camera_center, Number(camera.centerX), Number(camera.centerY));
      gl.uniform1f(this.uniforms.u_camera_scale, scale);
      gl.uniform1f(this.uniforms.u_density_scale, this.densityScale);
      gl.uniform1f(this.uniforms.u_exposure, Number(exposure));
      gl.uniform1f(this.uniforms.u_resource_opacity, Number(resourceOpacity));
      gl.uniform1f(this.uniforms.u_show_resource, showResources && data.resource ? 1 : 0);
      gl.uniform1f(this.uniforms.u_show_grid, showGrid && scale >= 6 ? 1 : 0);
      gl.uniform1f(this.uniforms.u_has_previous, previousData ? 1 : 0);
      gl.uniform1f(this.uniforms.u_motion_strength, Number(motionStrength));
      gl.uniform4fv(this.uniforms.u_channel_gain, gains);
      gl.uniform3fv(this.uniforms.u_palette_0, colors[0]);
      gl.uniform3fv(this.uniforms.u_palette_1, colors[1]);
      gl.uniform3fv(this.uniforms.u_palette_2, colors[2]);
      gl.uniform3fv(this.uniforms.u_palette_3, colors[3]);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
  }

  globalObject.ALIEN_GARDEN_LIVING_RENDERER_VERSION = VERSION;
  globalObject.AlienGardenLivingRenderer = LivingMicroscopeRenderer;
})(globalThis);
