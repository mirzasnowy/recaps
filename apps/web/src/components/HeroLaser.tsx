'use client';

import { useEffect, useRef } from 'react';

const vertexShader = `
  attribute vec2 position;
  varying vec2 uv;
  void main() {
    uv = vec2(.5 + .5*position.x, .5 - .5*position.y);
    gl_Position = vec4(position, 0.0, 1.0);
  }
`;

// Coordinates are CSS pixels. The origin is the point where the light meets
// the demo. The vertical streak and the two branches share the same clock.
const fragmentShader = `
  #ifdef GL_FRAGMENT_PRECISION_HIGH
  precision highp float;
  #else
  precision mediump float;
  #endif
  varying vec2 uv;
  uniform vec2 size;
  uniform vec4 path; // x, emitter y, demo y, visual scale
  uniform vec2 edges;
  uniform float time;
  uniform float lightMode;

  float soft(float d) {
    return exp(-d*d);
  }

  float random(vec2 cell) {
    vec3 p = fract(cell.xyx * vec3(0.1031, 0.1030, 0.0973));
    p += dot(p, p.yzx + 33.33);
    return fract((p.x + p.y) * p.z);
  }

  // Specks follow the light column, with an independent speed per lane.
  float motes(vec2 p) {
    float lane = floor(p.x / 6.0);
    p.y -= time * (12.0 + 34.0 * random(vec2(lane, 1.0)));
    vec2 grid = vec2(6.0, 17.0);
    vec2 id = floor(p / grid);
    vec2 pos = (fract(p / grid) - 0.5) * grid;
    float seed = random(id);
    pos += vec2((seed - 0.5) * 3.0, (random(id.yx) - 0.5) * 11.0);
    float flash = 0.5 + 0.5 * sin(3.0*time + seed*65.0);
    return smoothstep(0.66, 0.99, seed) * flash *
           soft(pos.x / 0.95) * soft(pos.y / 1.42) * soft(p.x / 57.0);
  }

  void main() {
    vec2 pixel = uv * size;
    float unit = path.w;
    float height = (path.z - path.y) / unit;
    float up = (path.z - pixel.y) / unit;
    float down = height - up;
    float x = (pixel.x - path.x) / unit;
    float width = (edges.y - edges.x) / unit;

    // Skip the unlit region above the headline.
    if (abs(x) > 590.0 && up > 380.0) {
      gl_FragColor = vec4(0.0);
      return;
    }

    float start = smoothstep(0.0, 0.23, time);
    float descent = smoothstep(0.17, 1.34, time);
    float spread = 1.0 - pow(1.0 - smoothstep(1.16, 2.62, time), 1.65);
    float hit = smoothstep(1.12, 1.42, time);
    float head = height * descent;
    float curtain = 1.0 - smoothstep(head - 18.0, head + 15.0, down);
    float pulse = sin(1.48*time + up*.008) * .045 + .03*sin(2.21*time - up*.013);
    float drift = sin(up*.014 - time * 1.42) + .6*sin(up*.023 + .78*time);
    float axis = x - drift * .72;
    float radius = abs(axis);
    float distanceToEdge = max(edges.x - pixel.x, pixel.x - edges.y) / unit;
    float frame = 1.0 - smoothstep(-12.0, 64.0, distanceToEdge);
    float endFade = smoothstep(-100.0, -12.0, up);
    float left = clamp(-x / width, 0.0, 1.0);
    float reach = (x < 0.0 ? path.x - edges.x : edges.y - path.x) / unit;
    float front = spread * (reach + 58.0) - abs(x);
    float sweep = smoothstep(-58.0, 33.0, front) * hit;

    // Separate the two sides of the halo so the spine stays white.
    vec3 iris = vec3(.54, .47, 1.0);
    vec3 rose = vec3(1.0, .46, .57);
    vec3 ice = vec3(.63, .85, 1.0);
    vec3 blush = vec3(1.0, .73, .63);
    vec3 tint = mix(iris, rose, smoothstep(-84.0, 90.0, x));
    vec3 glass = mix(ice, blush, smoothstep(-13.0, 18.0, axis));
    float sourceFade = smoothstep(-75.0, -6.0, down) * start;
    float lit = curtain * sourceFade;
    float fall = lit * (1.0 + pulse);
    float scatter = sourceFade * (1.0 - smoothstep(head - 75.0, head + 51.0, down));
    float neck = 1.0 + .46 * soft(down/64.0) + 1.18 * soft(up/68.0);
    float core = fall * (1.18 * soft(radius / (6.1*neck)) + .56 * soft(radius / 11.0));
    vec3 halo = scatter * (1.0 + pulse) * (glass * .47 * soft(radius/20.0) + tint * .31 * soft(radius/48.0)
                     + tint * .226 * soft(radius/132.0) + tint * .065 * soft(radius/279.0));

    // Draw the moving tip first. Its glow stays at the joint after impact.
    float tip = down - head;
    core += start * 1.22 * soft(tip / 16.0) * soft(axis / 12.0);
    halo += start * glass * soft(tip/38.0) * soft(axis/32.0) * .79;
    float source = soft((down + 3.0)/9.0) * soft(x/69.0);
    core += start * source * .78;
    halo += start * tint * (.50 * soft(down/36.0) * soft(x/105.0)
          + .45 * soft(down/17.0) * soft(x/73.0));
    float land = hit * frame;
    float flare = 1.0 + .08 * sin(time*1.27);
    float joint = soft(up/61.0) * soft(x/52.0);
    core += land * joint * flare;
    halo += land * glass * .45 * soft(up/108.0) * soft(x/119.0);

    // A fan of optical traces rounds the corner at slightly different radii.
    float corner = (abs(x)+5.0) * (max(0.0,up)+5.0);
    float edge = 0.0;
    for (int i = 0; i < 4; i++) {
      float j = float(i);
      float curve = 2100.0 + j*811.0 + 198.0*sin(time*1.12 + j*1.36);
      edge += soft((corner - curve) / (81.0 + j * 10.0)) * (0.47 - j*0.067);
    }
    core += land * edge * soft(up/168.0) * soft(x/190.0) * smoothstep(0.0,14.0,up);

    // The illuminated top edge dissipates as it moves away from the joint.
    float strength = (1.0 - left * .78) * frame * sweep;
    float gleam = .84 + .07 * sin(x*.012 + time*1.65);
    float ramp = 1.0 - .72*left;
    float rim = up / (ramp * 31.0);
    core += strength * (1.2 * soft(up / 9.0) + gleam * soft(rim));
    halo += strength * (mix(iris, glass, .53) * .69 * soft(rim*.49)
           + tint * .51 * soft(rim*.235) + tint * .17 * soft(rim*.145));
    float chase = .5 + .5*cos(time * 1.77 + .013 * x);
    core += strength * .24 * chase * soft(up/14.0);
    core += .86 * lit * motes(vec2(x,down));
    float noise = random(floor(pixel)) - .5;
    float grain = .034 * noise + .011 * cos(pixel.x*1.57) * cos(pixel.y*1.57);
    halo *= 1.0 + grain * 4.0;
    vec3 radiance = vec3(core) + halo;
    // Roll off the highlights without flattening the fine detail in the bend.
    radiance = 1.0 - exp(-radiance * (1.0 + .83 * radiance));
    float peak = max(radiance.r, max(radiance.g, radiance.b));

    // Give the white beam a pearlescent edge on light paper too.
    vec3 paper = mix(vec3(.55, .49, .77), vec3(.95, .59, .65), smoothstep(-55.0, 55.0, x));
    float glint = smoothstep(.28, 1.0, peak);
    float alpha = clamp(peak * mix(1.0, 1.65, lightMode), 0.0, 1.0) * endFade;
    vec3 rgb = clamp(radiance / max(.001, peak), 0.0, 1.0);
    rgb = mix(rgb, mix(paper, vec3(1.0), glint), lightMode);
    gl_FragColor = vec4(rgb * alpha, alpha);
  }
`;

function compile(gl: WebGLRenderingContext, type: number, source: string) {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
  gl.deleteShader(shader);
  return null;
}

function bindLaser(gl: WebGLRenderingContext) {
  const vertex = compile(gl, gl.VERTEX_SHADER, vertexShader);
  const fragment = compile(gl, gl.FRAGMENT_SHADER, fragmentShader);
  const program = vertex && fragment ? gl.createProgram() : null;
  if (program && vertex && fragment) {
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
  }
  if (vertex) gl.deleteShader(vertex);
  if (fragment) gl.deleteShader(fragment);
  if (!program) return null;
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return null;
  }

  const buffer = gl.createBuffer();
  if (!buffer) {
    gl.deleteProgram(program);
    return null;
  }
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, 'position');
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

  const size = gl.getUniformLocation(program, 'size');
  const path = gl.getUniformLocation(program, 'path');
  const edges = gl.getUniformLocation(program, 'edges');
  const time = gl.getUniformLocation(program, 'time');
  const lightMode = gl.getUniformLocation(program, 'lightMode');
  return {
    layout(canvas: HTMLCanvasElement, preview: HTMLElement, button: HTMLElement) {
      const w = canvas.clientWidth;
      const h = canvas.clientHeight;
      if (!w || !h) return;
      // Cap the pixel count on large and high-density displays.
      const density = Math.min(devicePixelRatio, 1.5, Math.sqrt(900_000 / (w * h)));
      canvas.width = Math.round(w * density);
      canvas.height = Math.round(h * density);
      const frame = preview.getBoundingClientRect();
      const bounds = canvas.getBoundingClientRect();
      const offset = bounds.left;
      const trigger = button.getBoundingClientRect();
      const mobile = w <= 1000;
      const x = mobile
        ? frame.right - offset - (w < 380 ? 4 : 13)
        : trigger.left + trigger.width / 2 - offset;
      const emitter = w <= 760 ? 78 : mobile ? 94 : 69;
      const base = frame.top - bounds.top;
      const scale = mobile ? Math.min(0.61, w / 875) : Math.min(1.1, w / 1450);

      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(size, w, h);
      gl.uniform4f(path, x, emitter, base, scale);
      gl.uniform2f(edges, frame.left - offset, frame.right - offset);
    },
    draw(seconds: number, light: boolean) {
      gl.uniform1f(lightMode, light ? 1 : 0);
      gl.uniform1f(time, seconds);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    release() {
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
    },
  };
}

export function HeroLaser() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const landing = canvas?.closest('.landing');
    const preview = landing?.querySelector<HTMLElement>('.preview-wrap');
    const button = landing?.querySelector<HTMLElement>('.public-actions .primary');
    if (!canvas || !preview || !button) return;

    const gl = canvas.getContext('webgl', {
      alpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'low-power',
    });
    if (!gl) {
      canvas.dataset.phase = 'fallback';
      return;
    }
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    let renderer = bindLaser(gl);
    if (!renderer) canvas.dataset.phase = 'fallback';
    let visible = true;
    let frame = 0;
    let lastFrame = 0;
    let seconds = motion.matches ? 3 : 0;

    const paint = () => {
      if (!renderer || gl.isContextLost()) return;
      renderer.draw(seconds, !document.documentElement.classList.contains('dark'));
      const phase = seconds < 1.16 ? 'fall' : seconds < 2.62 ? 'spread' : 'steady';
      if (canvas.dataset.phase !== phase) canvas.dataset.phase = phase;
    };

    const layout = () => {
      renderer?.layout(canvas, preview, button);
      paint();
    };

    function tick(now: number) {
      if (!lastFrame) lastFrame = now;
      const elapsed = now - lastFrame;
      if (elapsed >= (seconds < 2.62 ? 15 : 32)) {
        seconds += elapsed / 1000;
        lastFrame = now;
        paint();
      }
      frame = requestAnimationFrame(tick);
    }

    function update() {
      cancelAnimationFrame(frame);
      lastFrame = 0;
      if (motion.matches) seconds = 3;
      if (!renderer || !visible || document.hidden) return;
      paint();
      if (!motion.matches) frame = requestAnimationFrame(tick);
    }

    const onLost = (event: Event) => {
      event.preventDefault();
      renderer = null;
      canvas.dataset.phase = 'fallback';
      update();
    };

    const onRestored = () => {
      renderer = bindLaser(gl);
      layout();
      update();
    };

    const intersection = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      update();
    });
    const size = new ResizeObserver(layout);
    const theme = new MutationObserver(paint);
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    intersection.observe(canvas.closest('.intro') ?? canvas);
    size.observe(canvas);
    size.observe(button);
    size.observe(preview);
    motion.addEventListener('change', update);
    document.addEventListener('visibilitychange', update);
    canvas.addEventListener('webglcontextlost', onLost);
    canvas.addEventListener('webglcontextrestored', onRestored);
    layout();
    update();

    return () => {
      cancelAnimationFrame(frame);
      intersection.disconnect();
      size.disconnect();
      theme.disconnect();
      motion.removeEventListener('change', update);
      document.removeEventListener('visibilitychange', update);
      canvas.removeEventListener('webglcontextlost', onLost);
      canvas.removeEventListener('webglcontextrestored', onRestored);
      renderer?.release();
    };
  }, []);

  return (
    <div className="hero-laser" aria-hidden="true">
      <canvas ref={ref} />
    </div>
  );
}
