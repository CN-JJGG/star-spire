import { useEffect, useRef } from "react";
import { pub } from "./paths";
import { motion } from "./anim";

const vertexSource = `
  attribute vec2 position;
  varying vec2 screen;
  void main() {
    screen = position;
    gl_Position = vec4(position, 0.0, 1.0);
  }
`;

const fragmentSource = `
  precision mediump float;
  varying vec2 screen;
  uniform sampler2D surface;
  uniform float angle;

  void main() {
    float radius = dot(screen, screen);
    if (radius > 1.0) discard;
    float depth = sqrt(1.0 - radius);
    float longitude = atan(screen.x, max(depth, 0.00001));
    float latitude = asin(clamp(screen.y, -1.0, 1.0));
    vec2 uv = vec2(fract(0.5 + (longitude + angle) / 6.2831853), 0.5 - latitude / 3.1415927);
    gl_FragColor = texture2D(surface, uv);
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

/** Projects the original longitude/latitude texture onto a rotating sphere. */
export function OrbitPlanet({ path, animate, fps }: { path: string; animate: boolean; fps: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const angle = useRef(-32 * Math.PI / 180);
  const settings = useRef({ animate, fps });
  settings.current = { animate, fps };

  useEffect(() => {
    const canvas = ref.current;
    const gl = canvas?.getContext("webgl", { antialias: false });
    if (!canvas || !gl) return;
    const vertex = compile(gl, gl.VERTEX_SHADER, vertexSource);
    const fragment = compile(gl, gl.FRAGMENT_SHADER, fragmentSource);
    const program = gl.createProgram();
    const buffer = gl.createBuffer();
    const texture = gl.createTexture();
    const image = new Image();
    let frame = 0;

    const cleanUp = () => {
      image.onload = null;
      canvas.style.visibility = "hidden";
      cancelAnimationFrame(frame);
      gl.deleteShader(vertex);
      gl.deleteShader(fragment);
      gl.deleteProgram(program);
      gl.deleteBuffer(buffer);
      gl.deleteTexture(texture);
    };
    if (!vertex || !fragment || !program || !buffer || !texture) return cleanUp;
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return cleanUp;
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const position = gl.getAttribLocation(program, "position");
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
    const spin = gl.getUniformLocation(program, "angle");
    let previous = 0;
    let moving = false;

    const render = (now: number) => {
      frame = requestAnimationFrame(render);
      const active = settings.current.animate && motion.enabled && !document.hidden && document.hasFocus();
      const elapsed = now - previous;
      if (previous && elapsed < 1000 / Math.min(30, settings.current.fps)) return;
      if (previous && !active && !moving) return;
      if (previous && active && moving) angle.current = (angle.current + Math.min(elapsed, 100) * Math.PI / 110000) % (2 * Math.PI);
      previous = now;
      moving = active;
      gl.uniform1f(spin, angle.current);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    image.onload = () => {
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
      if (gl.getError() !== gl.NO_ERROR) return;
      gl.viewport(0, 0, canvas.width, canvas.height);
      render(performance.now());
      canvas.style.visibility = "visible";
    };
    image.src = pub(path);
    return cleanUp;
  }, [path]);

  return <canvas ref={ref} width={640} height={640} aria-hidden style={{
    position: "absolute", inset: 0, width: "100%", height: "100%", visibility: "hidden",
  }} />;
}
