import{E as e,d as t,k as n}from"./index-CxVvMBH8.js";var r=n(e(),1),i=t(),a={square:[[`@`],[`oo`,`oo`],[`xox`,`o@o`,`xox`],[`xoox`,`o@@o`,`o@@o`,`xoox`],[`xooox`,`oo@oo`,`o@@@o`,`oo@oo`,`xooox`],[`xox`,`o@o`,`xox`],[`xoox`,`o@@o`,`o@@o`,`xoox`],[`xooox`,`oo@oo`,`o@@@o`,`oo@oo`,`xooox`]],round:[[`@`],[`.x.`,`x@x`,`.x.`],[`.xx.`,`x@@x`,`x@@x`,`.xx.`],[`.xxx.`,`xo@ox`,`x@@@x`,`xo@ox`,`.xxx.`],[`..xxx..`,`.xooox.`,`xoo@oox`,`xo@@@ox`,`xoo@oox`,`.xooox.`,`..xxx..`],[`.xx.`,`x@@x`,`x@@x`,`.xx.`],[`.xxx.`,`xo@ox`,`x@@@x`,`xo@ox`,`.xxx.`],[`..xxx..`,`.xooox.`,`xoo@oox`,`xo@@@ox`,`xoo@oox`,`.xooox.`,`..xxx..`]],snowflake:[[`@`],[`.x.`,`x@x`,`.x.`],[`..x..`,`x.o.x`,`.o@o.`,`x.o.x`,`..x..`],[`...x...`,`.x.o.x.`,`..ooo..`,`xoo@oox`,`..ooo..`,`.x.o.x.`,`...x...`],[`....x....`,`.x..o..x.`,`..o.o.o..`,`...ooo...`,`xooo@ooox`,`...ooo...`,`..o.o.o..`,`.x..o..x.`,`....x....`],[`x...x`,`.o.o.`,`..@..`,`.o.o.`,`x...x`],[`x..x..x`,`.o.o.o.`,`..ooo..`,`xoo@oox`,`..ooo..`,`.o.o.o.`,`x..x..x`],[`x...x...x`,`.o..o..o.`,`..o.o.o..`,`...ooo...`,`xooo@ooox`,`...ooo...`,`..o.o.o..`,`.o..o..o.`,`x...x...x`]]},o=[`square`,`round`,`snowflake`],s=9,c=5,l=8,u=4e3,d=[.46,.27,.15,.08,.04],f=[16,24,34,48,66],p=[.42,.58,.76,.92,1],m=1.4,h=`#version 300 es
in vec2 aPosition;
void main() {
  gl_Position = vec4(aPosition, 0.0, 1.0);
}`,ee=`#version 300 es
in vec2 aCorner;
in vec4 aFlake;
uniform vec2 uGrid;
uniform vec4 uSizes;
uniform float uLargest;
flat out ivec2 vOrigin;
flat out ivec2 vCell;
flat out int vSize;
flat out float vLight;
void main() {
  int index = int(aFlake.z + 0.5);
  int slot = index % ${l};
  int variant = index / ${l};
  int level = slot < ${c} ? slot : slot - 3;
  float size = level == 0 ? 1.0 : (level == 1 ? uSizes.x : (level == 2 ? uSizes.y : (level == 3 ? uSizes.z : uLargest)));
  vec2 origin = floor(aFlake.xy) - floor(size * 0.5);
  origin.y = uGrid.y - origin.y - size;
  vec2 corner = origin + (aCorner * 0.5 + 0.5) * size;
  gl_Position = vec4(corner / uGrid * 2.0 - 1.0, 0.0, 1.0);
  vOrigin = ivec2(origin);
  vCell = ivec2(slot * ${s}, variant * ${s});
  vSize = int(size);
  vLight = aFlake.w;
}`,te=`#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uAtlas;
flat in ivec2 vOrigin;
flat in ivec2 vCell;
flat in int vSize;
flat in float vLight;
out vec4 outColor;
void main() {
  ivec2 local = ivec2(gl_FragCoord.xy) - vOrigin;
  if (local.x < 0 || local.y < 0 || local.x >= vSize || local.y >= vSize) discard;
  vec4 texel = texelFetch(uAtlas, vCell + local, 0);
  if (texel.r < 0.5) discard;
  outColor = vec4(vLight, texel.g * vLight, 0.0, 1.0);
}`,ne=`#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uPile;
uniform float uTime;
uniform float uLight;
out vec4 outColor;

float hash(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

void main() {
  ivec2 cell = ivec2(gl_FragCoord.xy);
  float height = texelFetch(uPile, ivec2(cell.x, 0), 0).r;
  float row = float(cell.y);
  if (row >= floor(height + 0.5)) discard;
  float below = floor(height + 0.5) - row;
  float crest = below <= 1.0 ? 1.0 : 0.0;
  ivec2 bayerCell = cell & 3;
  int bayerIndex = bayerCell.x + bayerCell.y * 4;
  float bayer[16] = float[16](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
  float threshold = (bayer[bayerIndex] + 0.5) / 16.0;
  float shade = clamp((below - 1.0) / 9.0, 0.0, 1.0) * 3.0;
  float step3 = floor(shade) + step(threshold, fract(shade));
  float body = 0.94 - step3 * 0.13;
  float glint = below <= 3.0 ? step(0.992, hash(vec2(cell) + floor(uTime * 1.1 + hash(vec2(cell.yx)) * 9.0))) : 0.0;
  float core = crest * 0.6 + glint;
  outColor = vec4(body, core, 0.0, 1.0) * uLight;
}`,re=`#version 300 es
precision highp float;
uniform sampler2D uSource;
uniform vec2 uTexel;
uniform vec2 uTarget;
out vec4 outColor;
void main() {
  vec2 uv = gl_FragCoord.xy / uTarget;
  vec4 sum = texture(uSource, uv) * 4.0;
  sum += texture(uSource, uv - uTexel);
  sum += texture(uSource, uv + uTexel);
  sum += texture(uSource, uv + vec2(uTexel.x, -uTexel.y));
  sum += texture(uSource, uv - vec2(uTexel.x, -uTexel.y));
  outColor = sum / 8.0;
}`,ie=`#version 300 es
precision highp float;
uniform sampler2D uSource;
uniform sampler2D uBase;
uniform vec2 uTexel;
uniform vec2 uTarget;
out vec4 outColor;
void main() {
  vec2 uv = gl_FragCoord.xy / uTarget;
  vec2 h = uTexel * 0.5;
  vec4 sum = texture(uSource, uv + vec2(-h.x * 2.0, 0.0));
  sum += texture(uSource, uv + vec2(h.x * 2.0, 0.0));
  sum += texture(uSource, uv + vec2(0.0, -h.y * 2.0));
  sum += texture(uSource, uv + vec2(0.0, h.y * 2.0));
  sum += texture(uSource, uv + vec2(-h.x, h.y)) * 2.0;
  sum += texture(uSource, uv + h) * 2.0;
  sum += texture(uSource, uv + vec2(h.x, -h.y)) * 2.0;
  sum += texture(uSource, uv - h) * 2.0;
  outColor = (sum / 12.0 + texture(uBase, uv)) * 0.5;
}`,ae=`#version 300 es
precision highp float;
uniform sampler2D uSnow;
uniform sampler2D uGlowMap;
uniform vec2 uResolution;
uniform vec2 uGrid;
uniform float uPixel;
uniform vec3 uColor;
uniform float uBrightness;
uniform float uGlow;
uniform float uFade;
uniform float uOpacity;
uniform float uLightMode;
out vec4 outColor;

float smootherstep(float edge, float x) {
  float t = clamp(x / max(edge, 0.0001), 0.0, 1.0);
  return t * t * t * (t * (t * 6.0 - 15.0) + 10.0);
}

void main() {
  vec2 uv = gl_FragCoord.xy / uResolution;
  ivec2 cell = ivec2(floor(gl_FragCoord.xy / uPixel));
  vec4 snow = texelFetch(uSnow, clamp(cell, ivec2(0), ivec2(uGrid) - 1), 0);
  vec2 glow = texture(uGlowMap, gl_FragCoord.xy / (uGrid * uPixel)).rg;
  float edge = uFade * 0.5;
  float mask = smootherstep(edge, uv.x) * smootherstep(edge, 1.0 - uv.x) * smootherstep(edge, uv.y) * smootherstep(edge, 1.0 - uv.y);
  mask *= uOpacity;
  float body = clamp(snow.r * uBrightness, 0.0, 1.0);
  float core = clamp(snow.g * uBrightness, 0.0, 1.0);
  float halo = clamp(glow.r * uGlow * uBrightness, 0.0, 1.0);
  if (uLightMode > 0.5) {
    vec3 tint = mix(uColor, vec3(1.0), clamp(core / max(body, 0.001), 0.0, 1.0) * 0.45);
    float alpha = body * 0.95;
    vec4 color = vec4(tint * alpha, alpha);
    float soft = halo * 0.22 * (1.0 - alpha);
    color += vec4(uColor * soft, soft);
    outColor = color * mask;
  } else {
    vec3 color = uColor * (body * 0.82 + core * 0.18) + uColor * halo * 0.55;
    color = 1.0 - exp(-color * 1.6);
    color *= mask;
    outColor = vec4(color, max(color.r, max(color.g, color.b)));
  }
}`,g=(e,t,n)=>Math.min(n,Math.max(t,e)),oe=e=>{let t=e>>>0;return()=>{t=t+0x6d2b79f5>>>0;let e=t;return e=Math.imul(e^e>>>15,e|1),(((e^=e+Math.imul(e^e>>>7,e|61))^e>>>14)>>>0)/4294967296}},_=(e,t,n)=>{let r=e.createShader(t);return r?(e.shaderSource(r,n),e.compileShader(r),e.getShaderParameter(r,e.COMPILE_STATUS)?r:(e.deleteShader(r),null)):null},v=(e,t,n,r)=>{let i=_(e,e.VERTEX_SHADER,t),a=_(e,e.FRAGMENT_SHADER,n),o=e.createProgram();if(!i||!a||!o)return null;if(e.attachShader(o,i),e.attachShader(o,a),r.forEach((t,n)=>e.bindAttribLocation(o,n,t)),e.linkProgram(o),e.deleteShader(i),e.deleteShader(a),!e.getProgramParameter(o,e.LINK_STATUS))return e.deleteProgram(o),null;let s={},c=e.getProgramParameter(o,e.ACTIVE_UNIFORMS);for(let t=0;t<c;t++){let n=e.getActiveUniform(o,t);n&&(s[n.name]=e.getUniformLocation(o,n.name))}return{program:o,uniforms:s}},se=()=>{let e=s*o.length,t=new Uint8Array(72*e*4);return o.forEach((e,n)=>{a[e].forEach((e,r)=>{e.forEach((e,i)=>{for(let a=0;a<e.length;a++){let o=e[a];if(o===`.`)continue;let c=((n*s+i)*72+r*s+a)*4;t[c]=255,t[c+1]=o===`@`?255:o===`o`?128:0,t[c+3]=255}})})}),{data:t,width:72,height:e}};function y({color:e=`#ffffff`,variant:t=`snowflake`,density:n=.5,speed:s=1,wind:_=.25,sway:y=.5,flakeSize:b=1,pixelSize:x=3,depth:S=.6,brightness:C=1,glow:w=.8,twinkle:T=.35,accumulate:E=!1,mouseInteraction:D=!0,intro:O=!0,fade:k=0,opacity:A=1,lightMode:j=!1,paused:M=!1,dpr:N,className:P=``,...F}){let ce=r.useRef(null),I=r.useRef(null),L=r.useRef(null),R={color:String(e),variant:Math.max(0,o.indexOf(t)),density:g(n,0,1),speed:s,wind:g(_,-2,2),sway:Math.max(0,y),flakeSize:g(b,0,2),pixelSize:Math.round(g(x,1,12)),depth:g(S,0,1),brightness:Math.max(0,C),glow:Math.max(0,w),twinkle:g(T,0,1),accumulate:E,mouseInteraction:D,intro:O,fade:g(k,0,1),opacity:g(A,0,1),lightMode:j,paused:M,dpr:N},z=r.useRef(R);return z.current=R,r.useEffect(()=>{let e=ce.current,t=I.current,n=t?.getContext(`webgl2`,{alpha:!0,premultipliedAlpha:!0,antialias:!1,depth:!1,stencil:!1});if(!e||!t||!n)return;let r={flake:v(n,ee,te,[`aCorner`,`aFlake`]),pile:v(n,h,ne,[`aPosition`]),down:v(n,h,re,[`aPosition`]),up:v(n,h,ie,[`aPosition`]),composite:v(n,h,ae,[`aPosition`])};if(Object.values(r).some(e=>!e))return;let i=se(),s=n.createTexture();n.bindTexture(n.TEXTURE_2D,s),n.texImage2D(n.TEXTURE_2D,0,n.RGBA,i.width,i.height,0,n.RGBA,n.UNSIGNED_BYTE,i.data),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MIN_FILTER,n.NEAREST),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MAG_FILTER,n.NEAREST);let _=n.createBuffer(),y=n.createVertexArray();n.bindVertexArray(y),n.bindBuffer(n.ARRAY_BUFFER,_),n.bufferData(n.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),n.STATIC_DRAW),n.enableVertexAttribArray(0),n.vertexAttribPointer(0,2,n.FLOAT,!1,0,0);let b=n.createBuffer(),x=n.createBuffer(),S=n.createVertexArray();n.bindVertexArray(S),n.bindBuffer(n.ARRAY_BUFFER,b),n.bufferData(n.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),n.STATIC_DRAW),n.enableVertexAttribArray(0),n.vertexAttribPointer(0,2,n.FLOAT,!1,0,0),n.bindBuffer(n.ARRAY_BUFFER,x),n.enableVertexAttribArray(1),n.vertexAttribPointer(1,4,n.FLOAT,!1,0,0),n.vertexAttribDivisor(1,1),n.bindVertexArray(null);let C=e=>{let t={texture:n.createTexture(),framebuffer:n.createFramebuffer(),width:0,height:0};return n.bindTexture(n.TEXTURE_2D,t.texture),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MIN_FILTER,e),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MAG_FILTER,e),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_WRAP_S,n.CLAMP_TO_EDGE),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_WRAP_T,n.CLAMP_TO_EDGE),t},w=(e,t,r)=>{(e.width!==t||e.height!==r)&&(e.width=t,e.height=r,n.bindTexture(n.TEXTURE_2D,e.texture),n.texImage2D(n.TEXTURE_2D,0,n.RGBA,t,r,0,n.RGBA,n.UNSIGNED_BYTE,null),n.bindFramebuffer(n.FRAMEBUFFER,e.framebuffer),n.framebufferTexture2D(n.FRAMEBUFFER,n.COLOR_ATTACHMENT0,n.TEXTURE_2D,e.texture,0))},T=C(n.NEAREST),E=n.createTexture();n.bindTexture(n.TEXTURE_2D,E),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MIN_FILTER,n.NEAREST),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MAG_FILTER,n.NEAREST),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_WRAP_S,n.CLAMP_TO_EDGE),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_WRAP_T,n.CLAMP_TO_EDGE);let D=new Float32Array,O=0,k=[C(n.LINEAR),C(n.LINEAR),C(n.LINEAR)],A=[C(n.LINEAR),C(n.LINEAR)],j=document.createElement(`canvas`).getContext(`2d`,{willReadFrequently:!0}),M=window.matchMedia?.(`(prefers-reduced-motion: reduce)`).matches??!1,N=new Map,P=e=>{if(N.has(e))return N.get(e);let t=[1,1,1];if(j){j.clearRect(0,0,1,1),j.fillStyle=`#ffffff`,j.fillStyle=e,j.fillRect(0,0,1,1);let[n,r,i]=j.getImageData(0,0,1,1).data;t=[n/255,r/255,i/255]}return N.set(e,t),t},F=oe(4271),R=[],B={width:1,height:1,ratio:1,pixel:1,gridWidth:1,gridHeight:1},V={x:0,y:0,vx:0,vy:0,inside:!1,time:0},H={time:0,intro:z.current.intro&&!M?0:1,push:0},U=new Float32Array(u*4),W=0,G=0,K=!0,le=(e,t)=>{let n=t.flakeSize-1,r=0,i=d.map((e,t)=>e*2.2**(n*(t-1.5))),a=i.reduce((e,t)=>e+t,0);for(let t=0;t<c;t++)if(r+=i[t]/a,e<=r)return t;return 4},q=(e,t,n)=>{e.level=le(F(),t),e.x=F()*(B.width+40)-20,e.y=n?-10-F()*30:F()*B.height,e.vx=0,e.vy=f[e.level],e.phase=F()*Math.PI*2,e.rate=.6+F()*.9,e.sparkle=F()*100,e.drift=.7+F()*.6,e.alt=F()<.5,e.reveal=F(),e.levelSize=t.flakeSize},J=e=>{let t=Math.round(g(B.width*B.height*e.density/1100,0,u));for(;R.length<t;){let t={};q(t,e,!1),R.push(t)}R.length>t&&(R.length=t)},ue=(e,t)=>{let n=e.speed,r=e.wind*46,i=H.push>.001&&V.inside,a=e.accumulate&&n>0&&D.length>0;for(let o of R){o.levelSize!==e.flakeSize&&(o.level=le(F(),e),o.levelSize=e.flakeSize);let s=o.level,l=1-e.depth*(1-(s+1)/c)*.75,u=Math.sin(H.time*o.rate+o.phase)*e.sway*(6+s*7),d=(r*l+u)*o.drift,p=f[s]*l*n*o.drift,m=1-Math.exp(-t*2.2);if(o.vx+=(d-o.vx)*m,o.vy+=(p-o.vy)*m,i){let e=o.x-V.x,n=o.y-V.y,r=Math.hypot(e,n);if(r<120&&r>.001){let i=1-r/120,a=i*i*i*H.push*1500*t,s=i*i*H.push*t*5;o.vx+=e/r*a+V.vx*s,o.vy+=n/r*a+V.vy*s}}if(o.x+=o.vx*t,o.y+=o.vy*t,a){let t=Math.floor(o.x/B.pixel);if(t>=0&&t<D.length){let n=B.height-D[t]*B.pixel;if(o.y>=n&&D[t]>.5){let n=s;for(let e=-n;e<=n;e++){let r=t+e;r>=0&&r<D.length&&(D[r]+=(.35+s*.15)*(1-Math.abs(e)/(n+1)))}q(o,e,!0),o.reveal=-1;continue}}}(n>=0?o.y>B.height+24:o.y<-24)&&(q(o,e,!0),o.reveal=-1,n<0&&(o.y=B.height+10+F()*30)),o.x<-24?o.x+=B.width+48:o.x>B.width+24&&(o.x-=B.width+48)}},de=(e,t)=>{if(!D.length)return;let n=Math.max(4,B.gridHeight*.08);if(e.accumulate&&e.speed>0){let r=(.25+e.density*.9)*t*Math.min(1,e.speed);for(let e=0;e<D.length;e++){let t=.55+.45*Math.sin(e*.045+Math.sin(e*.013)*2.1)*Math.sin(e*.021+1.3);D[e]<n*t&&(D[e]+=r*(.6+.8*t))}}for(let e=0;e<2;e++){let t=e===0;for(let e=0;e<D.length-1;e++){let n=t?e:D.length-2-e,r=D[n]-D[n+1];if(Math.abs(r)>1.2){let e=(Math.abs(r)-1.2)*.5*Math.sign(r);D[n]-=e,D[n+1]+=e}}}for(let r=0;r<D.length;r++){let i=Math.max(0,D[r]-n),a=e.accumulate&&e.speed>0?i*.8:2+D[r]*.6;D[r]=Math.max(0,D[r]-a*t)}},Y=(e,t,r,i)=>{n.bindFramebuffer(n.FRAMEBUFFER,t?t.framebuffer:null),n.viewport(0,0,r,i),n.useProgram(e.program),n.drawArrays(n.TRIANGLES,0,3)},X=(e,t,r,i)=>{n.activeTexture(n.TEXTURE0+r),n.bindTexture(n.TEXTURE_2D,i),n.uniform1i(e.uniforms[t],r)},Z=()=>{let e=z.current;w(T,B.gridWidth,B.gridHeight);let i=0,c=a[o[e.variant]].map(e=>e.length),u=H.intro*1.75;for(let t of R){let n=t.level,r=1-e.depth*(1-p[n]),a=Math.max(0,Math.sin(H.time*.9+t.sparkle))**60*e.twinkle,o=t.reveal<0||H.intro>=1?1:g((u-t.y/B.height-t.reveal*.25)/.35,0,1);if(o<=0)continue;let s=n>=2&&t.alt?n+3:n,c=i*4;U[c]=t.x/B.pixel,U[c+1]=t.y/B.pixel,U[c+2]=e.variant*l+s,U[c+3]=Math.min(1,r*(.85+a*.6))*o*o,i++}if(n.bindFramebuffer(n.FRAMEBUFFER,T.framebuffer),n.viewport(0,0,T.width,T.height),n.clearColor(0,0,0,0),n.clear(n.COLOR_BUFFER_BIT),D.length&&D.some(e=>e>.4)){n.bindTexture(n.TEXTURE_2D,E),O===D.length?n.texSubImage2D(n.TEXTURE_2D,0,0,0,O,1,n.RED,n.FLOAT,D):(O=D.length,n.texImage2D(n.TEXTURE_2D,0,n.R32F,O,1,0,n.RED,n.FLOAT,D));let t=r.pile;n.useProgram(t.program),n.activeTexture(n.TEXTURE0),n.bindTexture(n.TEXTURE_2D,E),n.uniform1i(t.uniforms.uPile,0),n.uniform1f(t.uniforms.uTime,H.time),n.uniform1f(t.uniforms.uLight,1-e.depth*.1),n.bindVertexArray(y),n.drawArrays(n.TRIANGLES,0,3)}if(i>0){let e=r.flake;n.useProgram(e.program),n.uniform2f(e.uniforms.uGrid,T.width,T.height),n.uniform4f(e.uniforms.uSizes,c[1],c[2],c[3],0),n.uniform1f(e.uniforms.uLargest,c[4]),n.activeTexture(n.TEXTURE0),n.bindTexture(n.TEXTURE_2D,s),n.uniform1i(e.uniforms.uAtlas,0),n.enable(n.BLEND),n.blendEquation(n.MAX),n.bindVertexArray(S),n.bindBuffer(n.ARRAY_BUFFER,x),n.bufferData(n.ARRAY_BUFFER,U.subarray(0,i*4),n.DYNAMIC_DRAW),n.drawArraysInstanced(n.TRIANGLE_STRIP,0,4,i),n.blendEquation(n.FUNC_ADD),n.disable(n.BLEND)}n.bindVertexArray(y);let d=T;for(let e=0;e<k.length;e++){let t=k[e];w(t,Math.max(1,Math.ceil(d.width/2)),Math.max(1,Math.ceil(d.height/2))),n.useProgram(r.down.program),n.uniform2f(r.down.uniforms.uTexel,1/d.width,1/d.height),n.uniform2f(r.down.uniforms.uTarget,t.width,t.height),X(r.down,`uSource`,0,d.texture),Y(r.down,t,t.width,t.height),d=t}for(let e=A.length-1;e>=0;e--){let t=e===A.length-1?k[k.length-1]:A[e+1],i=A[e];w(i,k[e].width,k[e].height),n.useProgram(r.up.program),n.uniform2f(r.up.uniforms.uTexel,1/t.width,1/t.height),n.uniform2f(r.up.uniforms.uTarget,i.width,i.height),X(r.up,`uSource`,0,t.texture),X(r.up,`uBase`,1,k[e].texture),Y(r.up,i,i.width,i.height)}let f=r.composite,m=f.uniforms;n.useProgram(f.program),n.uniform2f(m.uResolution,t.width,t.height),n.uniform2f(m.uGrid,T.width,T.height),n.uniform1f(m.uPixel,B.pixel*B.ratio),n.uniform3fv(m.uColor,P(e.color)),n.uniform1f(m.uBrightness,e.brightness),n.uniform1f(m.uGlow,e.glow),n.uniform1f(m.uFade,e.fade),n.uniform1f(m.uOpacity,e.opacity),n.uniform1f(m.uLightMode,+!!e.lightMode),X(f,`uSnow`,0,T.texture),X(f,`uGlowMap`,1,A[0].texture),Y(f,null,t.width,t.height)},et=e=>{if(W=0,!K||document.hidden)return;let t=z.current,n=G?Math.min(.05,(e-G)/1e3):1/60;G=e;let r=!t.paused&&!M;!t.intro||M?H.intro=1:H.intro<1&&(H.intro=Math.min(1,H.intro+n/m));let i=t.mouseInteraction&&V.inside&&!M?1:0;H.push+=(i-H.push)*(1-Math.exp(-n*(i?6:3))),V.vx*=Math.exp(-n*6),V.vy*=Math.exp(-n*6),J(t),r&&(H.time+=n,ue(t,n),de(t,n)),Z(),r||Math.abs(i-H.push)>.001?W=requestAnimationFrame(et):G=0},Q=()=>{!W&&K&&!document.hidden&&(W=requestAnimationFrame(et))},$=()=>{let n=z.current,r=Math.max(1,e.clientWidth),i=Math.max(1,e.clientHeight),a=Math.min(n.dpr||window.devicePixelRatio||1,2);B.width=r,B.height=i,B.ratio=a,B.pixel=Math.max(1,Math.round(n.pixelSize*a))/a,t.width=Math.max(1,Math.round(r*a)),t.height=Math.max(1,Math.round(i*a)),B.gridWidth=Math.max(1,Math.ceil(r/B.pixel)),B.gridHeight=Math.max(1,Math.ceil(i/B.pixel)),D.length!==B.gridWidth&&(D=new Float32Array(B.gridWidth)),J(n),Z(),Q()},tt=t=>{let n=e.getBoundingClientRect(),r=t.clientX-n.left,i=t.clientY-n.top,a=performance.now();if(V.inside&&V.time){let e=Math.max(1,a-V.time)/1e3;V.vx=g((r-V.x)/e,-3e3,3e3),V.vy=g((i-V.y)/e,-3e3,3e3)}V.x=r,V.y=i,V.time=a,V.inside=r>=0&&i>=0&&r<=n.width&&i<=n.height,Q()},nt=()=>{V.inside=!1,Q()},rt=()=>{G=0,Q()},it=new ResizeObserver($);it.observe(e);let at=new IntersectionObserver(e=>{(K=e.some(e=>e.isIntersecting))&&(G=0,Q())});at.observe(e),window.addEventListener(`pointermove`,tt,{passive:!0}),document.documentElement.addEventListener(`pointerleave`,nt),document.addEventListener(`visibilitychange`,rt),$();let ot=z.current.pixelSize,st=z.current.dpr;return L.current=()=>{let e=z.current;e.pixelSize!==ot||e.dpr!==st?(ot=e.pixelSize,st=e.dpr,$()):(J(e),W||Z(),Q())},()=>{cancelAnimationFrame(W),L.current=null,it.disconnect(),at.disconnect(),window.removeEventListener(`pointermove`,tt),document.documentElement.removeEventListener(`pointerleave`,nt),document.removeEventListener(`visibilitychange`,rt);for(let e of[T,...k,...A])n.deleteTexture(e.texture),n.deleteFramebuffer(e.framebuffer);for(let e of Object.values(r))n.deleteProgram(e.program);n.deleteTexture(s),n.deleteTexture(E),n.deleteBuffer(_),n.deleteBuffer(b),n.deleteBuffer(x),n.deleteVertexArray(y),n.deleteVertexArray(S),t.isConnected||n.getExtension(`WEBGL_lose_context`)?.loseContext()}},[]),r.useEffect(()=>{L.current?.()}),i.jsx(`div`,{ref:ce,className:`pixel-snow-container${P?` ${P}`:``}`,...F,children:i.jsx(`canvas`,{ref:I,className:`pixel-snow-canvas`,"aria-hidden":`true`})})}export{y as default};