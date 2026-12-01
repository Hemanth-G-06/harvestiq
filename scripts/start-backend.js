const { spawn } = require('child_process');
const path = require('path');

const rootDir = path.resolve(__dirname, '..');
const nodeBackendDir = path.join(rootDir, 'backend');
const pyBackendDir = path.join(rootDir, 'tomatoverse_backend');

console.log('🍅 Starting TOMATOVERSE Backend Stack...');
console.log('   1) Preserved ESP32 Sensor Bridge -> http://localhost:5001');
console.log('   2) TOMATOVERSE FastAPI Engine    -> http://localhost:8000');

const isWindows = process.platform === 'win32';

// 1. Start preserved Node.js sensor/MQTT/WS server (:5001) untouched
const nodeSensorProc = spawn('node', ['src/index.js'], {
  cwd: nodeBackendDir,
  stdio: 'inherit',
  shell: isWindows,
  env: { ...process.env, PORT: '5001' }
});

// 2. Start TOMATOVERSE FastAPI server (:8000)
const pyCmd = isWindows ? 'python' : 'python3';
const fastApiProc = spawn(
  pyCmd,
  ['-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000'],
  {
    cwd: pyBackendDir,
    stdio: 'inherit',
    shell: isWindows,
    env: { ...process.env, TOMATOVERSE_API_PORT: '8000' }
  }
);

function shutdown() {
  for (const proc of [nodeSensorProc, fastApiProc]) {
    if (!proc || proc.killed) continue;
    try {
      if (isWindows) {
        spawn('taskkill', ['/pid', String(proc.pid), '/f', '/t']);
      } else {
        proc.kill('SIGINT');
      }
    } catch (e) {}
  }
  setTimeout(() => process.exit(0), 600);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
