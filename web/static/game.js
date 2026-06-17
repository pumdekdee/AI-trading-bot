// ============================================================
// AI Trading Fund HQ — Full Scene Layout
// ============================================================

const canvas = document.getElementById('hq-canvas')
const ctx    = canvas.getContext('2d')

// ── Resize to window ──────────────────────────────────────
function resize() {
  canvas.width  = window.innerWidth
  canvas.height = window.innerHeight
}
window.addEventListener('resize', () => { resize(); drawScene() })
resize()

// ── Background images ──────────────────────────────────────
const BG = {}
const BG_FILES = {
  floor    : 'Main Trading Floor.png',
  research : 'Research Department Zone.png',
  command  : 'Command Center Zone.png',
  support  : 'Support Operations Zone.png',
  pattern  : 'Pattern Department Zone.png',
  window   : 'Space Window.png',
}

let bgLoaded = 0
const bgTotal = Object.keys(BG_FILES).length

function loadBGs(onComplete) {
  Object.entries(BG_FILES).forEach(([key, file]) => {
    const img = new Image()
    img.onload  = () => { bgLoaded++; if (bgLoaded === bgTotal) onComplete() }
    img.onerror = () => { bgLoaded++; console.warn('Missing:', file); if (bgLoaded === bgTotal) onComplete() }
    img.src = '/static/sprites/' + encodeURIComponent(file)
    BG[key] = img
  })
}

// ── Draw helpers ───────────────────────────────────────────
function drawImg(key, dx, dy, dw, dh, alpha=1) {
  const img = BG[key]
  if (!img || !img.complete || !img.naturalWidth) {
    // fallback color block
    const colors = {
      floor:'#080018', research:'#0a0025', command:'#1a1000',
      support:'#1a0000', pattern:'#001a08', window:'#000a1a'
    }
    ctx.fillStyle = colors[key] || '#080018'
    ctx.fillRect(dx, dy, dw, dh)
    return
  }
  ctx.globalAlpha = alpha
  ctx.drawImage(img, dx, dy, dw, dh)
  ctx.globalAlpha = 1
}

// ── Main scene draw ────────────────────────────────────────
function drawScene() {
  const W = canvas.width
  const H = canvas.height

  ctx.clearRect(0, 0, W, H)

  // proportional zone sizes
  const topH    = Math.round(H * 0.08)   // Space window strip
  const sideW   = Math.round(W * 0.18)   // Research / Pattern side panels
  const cmdH    = Math.round(H * 0.35)   // Command center height
  const supH    = Math.round(H * 0.30)   // Support zone height
  const centerW = W - sideW * 2          // Center width
  const bodyH   = H - topH               // Below top strip

  // ── 1. Main Trading Floor — full background base ──────
  drawImg('floor', 0, 0, W, H)

  // ── 2. Space Window — top strip ──────────────────────
  drawImg('window', 0, 0, W, topH, 0.92)

  // ── 3. Research — left panel ─────────────────────────
  drawImg('research', 0, topH, sideW, bodyH, 0.90)

  // ── 4. Pattern — right panel ─────────────────────────
  drawImg('pattern', W - sideW, topH, sideW, bodyH, 0.90)

  // ── 5. Command — center top ──────────────────────────
  drawImg('command', sideW, topH, centerW, cmdH, 0.92)

  // ── 6. Support — center bottom ───────────────────────
  drawImg('support', sideW, topH + cmdH, centerW, supH, 0.90)

  // ── Overlay zone border glow ─────────────────────────
  drawZoneBorders(W, H, topH, sideW, centerW, cmdH, supH)

  // ── HUD labels ────────────────────────────────────────
  drawHUD(W, H, topH, sideW, centerW, cmdH, supH)
}

function drawZoneBorders(W, H, topH, sideW, centerW, cmdH, supH) {
  const zones = [
    { x:0,          y:topH,         w:sideW,    h:H-topH,  color:'#7c44ff', label:'' },
    { x:W-sideW,    y:topH,         w:sideW,    h:H-topH,  color:'#44ff88', label:'' },
    { x:sideW,      y:topH,         w:centerW,  h:cmdH,    color:'#ffd700', label:'' },
    { x:sideW,      y:topH+cmdH,    w:centerW,  h:supH,    color:'#ff4444', label:'' },
  ]
  zones.forEach(z => {
    ctx.strokeStyle = z.color
    ctx.lineWidth   = 1.5
    ctx.globalAlpha = 0.5
    ctx.strokeRect(z.x, z.y, z.w, z.h)
    ctx.globalAlpha = 1
  })
}

function drawHUD(W, H, topH, sideW, centerW, cmdH, supH) {
  ctx.font      = 'bold 10px "Press Start 2P", monospace'
  ctx.textAlign = 'left'

  const labels = [
    { text:'RESEARCH', x: sideW*0.5,         y: topH+16,        color:'#9966ff' },
    { text:'PATTERN',  x: W-sideW+8,         y: topH+16,        color:'#44ff88' },
    { text:'COMMAND',  x: sideW+centerW*0.5, y: topH+16,        color:'#ffd700', center:true },
    { text:'SUPPORT',  x: sideW+centerW*0.5, y: topH+cmdH+16,   color:'#ff6666', center:true },
  ]

  labels.forEach(l => {
    ctx.fillStyle = l.color
    ctx.globalAlpha = 0.7
    if (l.center) {
      ctx.textAlign = 'center'
      ctx.fillText(l.text, l.x, l.y)
      ctx.textAlign = 'left'
    } else {
      ctx.fillText(l.text, l.x, l.y)
    }
    ctx.globalAlpha = 1
  })

  // top bar
  ctx.fillStyle   = 'rgba(0,0,0,0.5)'
  ctx.fillRect(0, 0, W, topH)
  ctx.fillStyle   = '#cc44ff'
  ctx.font        = '9px "Press Start 2P", monospace'
  ctx.textAlign   = 'left'
  ctx.globalAlpha = 1
  ctx.fillText('AI TRADING FUND HQ', 12, topH*0.65)
  const now = new Date()
  const pad = v => String(v).padStart(2,'0')
  ctx.fillStyle = '#44ffcc'
  ctx.textAlign = 'right'
  ctx.fillText(pad(now.getHours())+':'+pad(now.getMinutes())+':'+pad(now.getSeconds()), W-12, topH*0.65)
}

// ── Animation loop ─────────────────────────────────────────
function loop() {
  drawScene()
  requestAnimationFrame(loop)
}

// ── Init ───────────────────────────────────────────────────
loadBGs(() => {
  console.log('✅ Backgrounds loaded')
  loop()
})