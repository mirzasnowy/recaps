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

  uniform sampler2D mist;
  uniform float slope;

  // Warp a slowly moving low-frequency field before sampling the fine wisps.
  float cloud(vec2 p) {
    vec2 q = p / vec2(175.,92.) + time * vec2(-.055,.03);
    vec2 warp = vec2(texture2D(mist,q/256.).r, texture2D(mist,(q+16.)/256.).r);
    q += (warp - .5)*1.5;
    float n = 0.;
    float weight = .53;
    for (int i=0; i<5; i++) {
      n += weight * texture2D(mist,q/256.).r;
      q = mat2(1.74,-1.12,1.12,1.74)*q + vec2(4.,time*.045);
      weight *= .51;
    }
    return smoothstep(.18,.84,n);
  }

  void main() {
    vec2 pixel = uv * size;
    float unit = path.w;
    float height = (path.z - path.y) / unit;
    float up = (path.z - pixel.y) / unit;
    float down = height - up;
    float x = (pixel.x - path.x) / unit;
    float width = (edges.y - edges.x) / unit;
    // Project the tilted right edge onto the same plane as the incoming light.
    float side = (pixel.x - edges.y) / unit + min(up, 0.) * slope;
    float r = 23. / unit;
    vec2 corner = vec2(side,up) + r;
    float rim = max(0., length(max(corner, 0.)) + min(max(corner.x,corner.y),0.) - r);
    if ((up < -r && side < -2.) || (x < -745. && up > 420.)) {
      gl_FragColor = vec4(0.);
      return;
    }

    float start = smoothstep(0.,.2,time);
    float head = height * smoothstep(.13,1.32,time);
    float tip = down - head;
    float lit = start * (1. - smoothstep(-14.,12.,tip)) * smoothstep(-14.,1.,down);
    float hit = smoothstep(1.12,1.42,time);
    float spread = 1. - pow(1. - smoothstep(1.16,2.62,time), 1.65);
    float reach = x < 0. ? (path.x - edges.x)/unit : (edges.y - path.x)/unit + 550.;
    float sweep = hit * smoothstep(-42.,40.,spread*(reach+50.) - abs(x) + min(up,0.));
    float pulse = .96 + .035*sin(1.6*time+up*.011) + .025*sin(2.4*time-up*.008);
    float axis = x + .24*sin(up*.03-time);
    float d = abs(axis);
    float level = clamp(down / height, 0., 1.);
    float top = smoothstep(.015,.44,level);
    float sky = smoothstep(-55.,25.,up);
    float air = 0.;
    if (up > 0. && x > -745.) air = cloud(vec2(x,down));

    // Smoke drifts across the beam. Light grazes the upper and lower folds.
    vec3 iris = vec3(.54,.47,1.);
    vec3 rose = vec3(1.,.46,.57);
    vec3 ice = vec3(.63,.85,1.);
    vec3 blush = vec3(1.,.73,.63);
    vec3 tint = mix(iris,rose,smoothstep(-84.,90.,x));
    vec3 light = vec3(0.);
    float fog = soft((x-78.)/393.) * (.046 + .15*air);
    float wisp = soft((down-height*.19-.14*x+47.*air)/64.)*soft((x+250.)/272.);
    float reflection = soft((down-height*.29+.17*x+22.*air)/26.) * soft((x-120.)/96.);
    float plume = soft((down-height*.36-.06*x+36.*air)/85.) * soft((x-118.)/205.);
    light += mix(iris,blush,smoothstep(-170.,220.,x)) * (fog+.155*wisp*air) * smoothstep(-720.,-340.,x);
    light += rose * (.22*plume*air + .44*reflection*(.6+air));
    light += rose * .68 * soft((x-196.)/168.) * soft((up-155.)/99.) * (.21+.38*air);
    light *= start * sky * smoothstep(-80.,110.,down) * (.25+.75*lit);
    light *= .24 * smoothstep(-385.,-30.,x);

    // Linear filaments converge to a narrow white core at the top. The base
    // opens gradually, with fine traces following the reciprocal curve.
    float neck = .68 + 3.3*top + 1.1*level + 1000.*level/(max(up,0.)+10.);
    float column = (.82+.57*top) * soft(d/neck) + .32*soft(d/(neck*1.78));
    vec3 glass = mix(ice,blush,smoothstep(-13.,18.,axis));
    vec3 beam = vec3(column) + glass*(.27+.28*top)*soft(d/16.)
      + tint * (.29*soft(d/46.)+.12*soft(d/106.));
    beam += .32 * soft((d-8.-sin(time)*.43)/.88) * (1.-level);
    beam += .44 * motes(vec2(x,down));
    light += lit * pulse * beam * (1.-smoothstep(0.,32.,-up));
    // A small emitter at the bottom of the signup action.
    light += start * (vec3(.84)*soft(d/34.)*soft(down/7.) + tint*.54*soft(d/72.)*soft(down/20.));
    light += start * (1.-hit) * (vec3(1.5)*soft(d/8.)*soft(tip/13.) + glass*soft(d/30.)*soft(tip/31.));

    // The top edge and right-hand spill share one continuous rounded distance.
    float left = clamp(-x / width,0.,1.);
    float fade = 1. - smoothstep(.29,.72,left);
    float canopy = .33 + .67*soft(x/468.);
    float altitude = rim/canopy;
    vec3 hue = mix(iris,ice,.27);
    hue = mix(hue,rose,smoothstep(-88.,110.,x));
    float west = 1.-smoothstep(-266.,139.,x);
    float veil = .075*soft(altitude/224.) + .34*soft(altitude/124.) + .44*soft(altitude/58.);
    vec3 pool = hue * veil + vec3(.3,.32,.43)*west*soft(altitude/101.);
    pool += vec3(.92,.94,1.) * (1.65*soft(rim/7.) + .84*soft(altitude/20.)*soft(x/228.));
    pool += tint * .28*soft(x/152.)*soft(rim/109.);
    float traces = 0.;
    for(int i=0;i<5;i++) {
      float j = float(i);
      float curve = 2240. + j*737. + 116.*sin(time*.94+j*1.38);
      traces += soft(((d+4.)*(max(up,0.)+6.) - curve)/(92.+j*11.)) * (.26-j*.042);
    }
    pool += traces * soft(up/179.) * soft(d/157.) * smoothstep(0.,14.,up);
    pool *= 1. - .64*smoothstep(62.,153.,up)*smoothstep(18.,158.,-x);
    pool *= 1. - smoothstep(0.,55.,-up);
    light += sweep * fade * pool * (.98+.035*sin(time*1.27+x*.012));
    // Refraction widens gradually down the glass edge from blush through violet.
    float y = max(-up,0.);
    float extent = 6. + .12*y;
    float lateral = rim/extent;
    float skirt = smoothstep(-12.,28.,-up) * smoothstep(-r,0.,side);
    vec3 fringe = mix(blush,rose,smoothstep(105.,281.,y));
    vec3 shaft = mix(vec3(1.),vec3(.94,.54,.73),smoothstep(200.,420.,y));
    vec3 sideLight = shaft * (2.08-.93*smoothstep(157.,430.,y)) * soft(lateral*.85)
      + fringe * .89 * soft((lateral-1.19)/.39) + iris * .74*soft((lateral-1.79)/.96);
    light += sweep * skirt * sideLight;
    light += sweep * rose * .25 * soft(side/118.) * soft(up/168.);
    float grain = random(floor(pixel))-.5;
    float screen = cos(pixel.x*2.094)*cos(pixel.y*2.094);
    light += vec3(.06*grain+.067*screen) * min(1.,length(light)*2.5);
    light = max(light,0.);
    vec3 radiance = 1.-exp(-light*(1.+.55*light));
    float peak = max(radiance.r,max(radiance.g,radiance.b));
    vec3 paper = mix(vec3(.55,.49,.77),vec3(.95,.59,.65),smoothstep(-55.,55.,x));
    vec3 rgb = radiance / max(peak,.001);
    rgb = mix(rgb,mix(paper,vec3(1.),smoothstep(.27,1.,peak)),lightMode);
    float fadeOut = 1.-smoothstep(291.,501.,y);
    float alpha = peak * fadeOut * mix(1.,smoothstep(.04,.7,peak),lightMode);
    gl_FragColor = vec4(rgb*alpha,alpha);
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

  // A repeatable noise tile for the mist, sampled with bilinear filtering.
  const mist = gl.createTexture();
  if (!mist) {
    gl.deleteBuffer(buffer);
    gl.deleteProgram(program);
    return null;
  }
  const tile = new Uint8Array(256 * 256);
  let seed = 437;
  for (let i = 0; i < tile.length; i++) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    tile[i] = seed >>> 24;
  }
  gl.bindTexture(gl.TEXTURE_2D, mist);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, 256, 256, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, tile);
  const slope = gl.getUniformLocation(program, 'slope');
  let projection = 0;
  const size = gl.getUniformLocation(program, 'size');
  const path = gl.getUniformLocation(program, 'path');
  const edges = gl.getUniformLocation(program, 'edges');
  const time = gl.getUniformLocation(program, 'time');
  const lightMode = gl.getUniformLocation(program, 'lightMode');
  return {
    layout(canvas: HTMLCanvasElement, preview: HTMLElement, x: number, emitter: number) {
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
      projection = frame.width / (2 * parseFloat(getComputedStyle(preview).perspective));
      const mobile = w <= 1000;
      const base = frame.top - bounds.top;
      const scale = mobile ? Math.min(0.75, w / 875) : Math.min(1.1, w / 1320);

      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(size, w, h);
      gl.uniform4f(path, x, emitter, base, scale);
      gl.uniform2f(edges, frame.left - offset, frame.right - offset);
    },
    draw(seconds: number, light: boolean, fold: number) {
      gl.uniform1f(slope, Math.tan((fold * 25 * Math.PI) / 180) * projection);
      gl.uniform1f(lightMode, light ? 1 : 0);
      gl.uniform1f(time, seconds);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    release() {
      gl.deleteTexture(mist);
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
    const header = landing?.querySelector<HTMLElement>('.public-header');
    const layer = canvas?.parentElement;
    if (!canvas || !preview || !button || !header || !layer) return;

    // Use the resting header position even when the navigation is sticky.
    const anchor = () => {
      const trigger = button.getBoundingClientRect();
      const bounds = layer.getBoundingClientRect();
      const x = trigger.width
        ? trigger.left + trigger.width / 2 - bounds.left
        : preview.getBoundingClientRect().right - bounds.left - 5;
      const emitter = trigger.width
        ? layer.parentElement!.getBoundingClientRect().top -
          bounds.top -
          (header.offsetHeight - trigger.height) / 2
        : 76;
      layer.style.setProperty('--axis', x + 'px');
      layer.style.setProperty('--origin', emitter + 'px');
      return { x, emitter };
    };

    const gl = canvas.getContext('webgl', {
      alpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'low-power',
    });
    if (!gl) {
      canvas.dataset.phase = 'fallback';
      const resize = new ResizeObserver(anchor);
      resize.observe(button);
      resize.observe(layer);
      anchor();
      return () => resize.disconnect();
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
      const fold = Number(preview.style.getPropertyValue('--fold'));
      renderer.draw(seconds, !document.documentElement.classList.contains('dark'), motion.matches ? 0 : fold);
      const phase = seconds < 1.16 ? 'fall' : seconds < 2.62 ? 'spread' : 'steady';
      if (canvas.dataset.phase !== phase) canvas.dataset.phase = phase;
    };

    const layout = () => {
      const { x, emitter } = anchor();
      renderer?.layout(canvas, preview, x, emitter);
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
    size.observe(button);
    size.observe(canvas);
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
