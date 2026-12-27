"use strict";
// 사진 한 장을 살아 있는 것처럼 움직인다. 모든 계산은 브라우저 안에서 하고 사진을 어디에도 보내지 않는다.
// 얼굴이 가운데 있는 상반신 사진을 전제로, 가까운 곳(얼굴)을 배경보다 조금 더 움직여 입체감을 낸다.
const Living = (() => {
  const VERTEX = "attribute vec2 p; varying vec2 uv; void main(){ uv=vec2(p.x+1.,1.-p.y)/2.; gl_Position=vec4(p,0.,1.); }";
  // 좌표는 가로를 1로 잰다. 각 선(입, 눈)은 중심·방향·반폭으로 나타내고, 선 안에서의 위치 u는 -1~1이다.
  const FRAGMENT = `precision highp float;
    varying vec2 uv; uniform sampler2D photo; uniform float t; uniform float talk; uniform float ratio;
    uniform vec2 center;
    uniform vec4 mouth; uniform vec4 mouthFit; uniform float open;   // 중심, 방향×반폭 / 입술선 깊이, 턱까지 거리
    uniform vec4 eye[2]; uniform vec4 eyeFit[2]; uniform float blink; // 중심, 방향×반폭 / 윗선, 아랫선, 눈꺼풀 높이
    float dark = 0.; float depth = 0.;

    vec2 moveMouth(vec2 q){
      float w = length(mouth.zw); if (w < .001 || open < .001) return q;
      vec2 along = mouth.zw / w; vec2 down = vec2(-along.y, along.x);
      vec2 r = q - mouth.xy; float u = dot(r, along) / w;
      float arch = max(0., 1. - u*u);
      float d = dot(r, down) - mouthFit.x * arch;      // 입술선 아래로 얼마나 내려왔나
      float gap = open * w * arch;
      float reach = mouthFit.y * 1.7;
      if (d <= 0. || d >= reach || gap <= 0.) return q;
      dark = smoothstep(0., w*.035, d) * (1. - smoothstep(gap - w*.035, gap + .0005, d)) * smoothstep(0., w*.06, gap);
      depth = d / max(gap, .0001);
      float pull = gap * (1. - smoothstep(gap, reach, d));
      return q - down * min(pull, d);
    }
    vec2 moveEye(vec2 q, vec4 e, vec4 fit){
      float w = length(e.zw); if (w < .001 || blink < .001) return q;
      vec2 along = e.zw / w; vec2 down = vec2(-along.y, along.x);
      vec2 r = q - e.xy; float u = dot(r, along) / w;
      float arch = max(0., 1. - u*u);
      float top = fit.x * arch; float edge = mix(top, fit.y * arch, blink);
      float lid = fit.z; float d = dot(r, down);
      if (arch <= 0. || d <= top - lid || d >= edge) return q;
      float from = top - lid + (d - top + lid) * lid / (lid + edge - top);
      return q + down * (from - d);
    }
    void main(){
      vec2 p = (uv - .5) * .95 + .5;
      vec2 f = (p - center) / vec2(.30, .30);
      float head = exp(-dot(f, f));
      float chest = smoothstep(center.y + .18, center.y + .55, p.y);
      vec2 sway = vec2(sin(t*.55)*.013 + sin(t*.23)*.006, sin(t*.41)*.007);
      sway += talk * vec2(sin(t*1.9)*.004, sin(t*3.1)*.006);
      vec2 q = p - sway * head - vec2(0., sin(t*1.25)*.006) * chest;
      q.y *= ratio;
      q = moveMouth(q);
      q = moveEye(q, eye[0], eyeFit[0]);
      q = moveEye(q, eye[1], eyeFit[1]);
      q.y /= ratio;
      vec3 color = texture2D(photo, clamp(q, 0., 1.)).rgb;
      vec3 inside = mix(vec3(.20, .07, .07), vec3(.33, .13, .13), smoothstep(.55, 1., depth));
      gl_FragColor = vec4(mix(color, inside, dark), 1.);
    }`;
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let gl = null;
  let at = null;
  const photos = {}; // who → { texture, ratio }
  let talkUntil = 0;
  let loudness = null; // 목소리가 나올 때 지금 소리 크기(0~1)를 알려주는 함수
  let talk = 0;
  let open = 0;
  const blinks = { as_is: 0, changed: 0 }; // 다음에 눈을 깜빡일 시각
  let running = false;

  function start() {
    const context = document.createElement("canvas").getContext("webgl", { preserveDrawingBuffer: true });
    if (!context) return false;
    const program = context.createProgram();
    for (const [type, source] of [[context.VERTEX_SHADER, VERTEX], [context.FRAGMENT_SHADER, FRAGMENT]]) {
      const shader = context.createShader(type);
      context.shaderSource(shader, source);
      context.compileShader(shader);
      context.attachShader(program, shader);
    }
    context.linkProgram(program);
    if (!context.getProgramParameter(program, context.LINK_STATUS)) return false;
    context.useProgram(program);
    context.bindBuffer(context.ARRAY_BUFFER, context.createBuffer());
    context.bufferData(context.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), context.STATIC_DRAW);
    context.enableVertexAttribArray(0);
    context.vertexAttribPointer(context.getAttribLocation(program, "p"), 2, context.FLOAT, false, 0, 0);
    gl = context;
    at = {};
    for (const name of ["t", "talk", "ratio", "center", "mouth", "mouthFit", "open", "eye", "eyeFit", "blink"]) {
      at[name] = gl.getUniformLocation(program, name);
    }
    return true;
  }

  // 두 끝점과 선 위의 점들을 셰이더가 쓰는 중심·방향·깊이로 바꾼다
  function line([left, right], others, ratio) {
    const tall = ([x, y]) => [x, y * ratio];
    const [a, b] = [tall(left), tall(right)];
    const middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const half = [(b[0] - a[0]) / 2, (b[1] - a[1]) / 2];
    const width = Math.hypot(...half);
    const depth = (point) => {
      const [x, y] = tall(point);
      return ((x - middle[0]) * -half[1] + (y - middle[1]) * half[0]) / width;
    };
    return { axis: [...middle, ...half], width, depths: others.map(depth) };
  }

  function rig(face, ratio) {
    const none = { center: [0.5, 0.4], mouth: [0, 0, 0, 0], mouthFit: [0, 0, 0, 0], eye: Array(8).fill(0), eyeFit: Array(8).fill(0) };
    if (!face) return none;
    const mouth = line(face.mouth, [face.lip, face.chin], ratio);
    const eyes = face.eyes.map(({ corners, top, bottom, brow }) => line(corners, [top, bottom, brow], ratio));
    return {
      center: face.nose,
      mouth: mouth.axis,
      mouthFit: [mouth.depths[0], mouth.depths[1] - mouth.depths[0], 0, 0],
      eye: eyes.flatMap((eye) => eye.axis),
      eyeFit: eyes.flatMap(({ depths: [top, bottom, brow] }) => [top, bottom, Math.max((top - brow) * 0.55, 0.005), 0]),
    };
  }

  function blink(who, now) {
    const since = now - blinks[who];
    if (since > 330) blinks[who] = now + 2200 + Math.random() * 3600;
    if (since < 0 || since > 330) return 0;
    return since < 110 ? since / 110 : since < 150 ? 1 : (330 - since) / 180;
  }

  function frame(now) {
    const targets = [...document.querySelectorAll("canvas.living")];
    running = targets.length > 0;
    if (!running) return;
    const target = loudness ? loudness() : now < talkUntil ? 1 : 0;
    talk += (target - talk) * 0.08;
    const wide = loudness ? Math.pow(target, 0.8) * 0.34 : 0; // 소리가 있을 때만 입을 연다
    open += (wide - open) * (wide > open ? 0.45 : 0.28);
    for (const el of targets) {
      const photo = photos[el.dataset.who];
      if (!el.clientWidth || !photo) continue; // 숨은 화면은 그리지 않는다
      const { ratio } = photo;
      gl.bindTexture(gl.TEXTURE_2D, photo.texture);
      const width = Math.min(1024, Math.round(Math.max(el.clientWidth, el.clientHeight / ratio) * Math.min(devicePixelRatio, 2)));
      const height = Math.round(width * ratio);
      if (el.width !== width || el.height !== height) { el.width = width; el.height = height; }
      if (gl.canvas.width !== width || gl.canvas.height !== height) {
        gl.canvas.width = width;
        gl.canvas.height = height;
        gl.viewport(0, 0, width, height);
      }
      gl.uniform1f(at.t, now / 1000 + (el.dataset.who === "changed" ? 4.7 : 0));
      gl.uniform1f(at.talk, talk);
      gl.uniform1f(at.ratio, ratio);
      gl.uniform2fv(at.center, photo.rig.center);
      gl.uniform4fv(at.mouth, photo.rig.mouth);
      gl.uniform4fv(at.mouthFit, photo.rig.mouthFit);
      gl.uniform4fv(at.eye, photo.rig.eye);
      gl.uniform4fv(at.eyeFit, photo.rig.eyeFit);
      gl.uniform1f(at.open, open);
      gl.uniform1f(at.blink, blink(el.dataset.who, now));
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      el.getContext("2d").drawImage(gl.canvas, 0, 0);
    }
    requestAnimationFrame(frame);
  }

  return {
    // 움직일 수 없는 환경이거나 사용자가 움직임을 줄였으면 false: 그냥 사진을 보여주면 된다
    async load(who, image) {
      if (still.matches || (!gl && !start())) return false;
      const ratio = image.naturalHeight / image.naturalWidth;
      const face = await Landmarks.find(image);
      if (photos[who]) gl.deleteTexture(photos[who].texture);
      photos[who] = { texture: gl.createTexture(), ratio, rig: rig(face, ratio) };
      gl.bindTexture(gl.TEXTURE_2D, photos[who].texture);
      for (const [key, value] of [["WRAP_S", "CLAMP_TO_EDGE"], ["WRAP_T", "CLAMP_TO_EDGE"], ["MIN_FILTER", "LINEAR"]]) {
        gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${key}`], gl[value]);
      }
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image);
      return true;
    },
    canvas(who, label) {
      const el = document.createElement("canvas");
      el.className = "living";
      el.dataset.who = who;
      el.setAttribute("role", "img");
      el.setAttribute("aria-label", label);
      if (!running) { running = true; requestAnimationFrame(frame); }
      return el;
    },
    speak(text) { talkUntil = performance.now() + Math.min(12000, 800 + text.length * 70); },
    follow(source) { loudness = source; },
    hush() { talkUntil = 0; loudness = null; },
  };
})();
