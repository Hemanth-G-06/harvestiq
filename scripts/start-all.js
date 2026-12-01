const { spawn } = require('child_process');
const path = require('path');

const rootDir = path.resolve(__dirname, '..');
const frontendDir = path.join(rootDir, 'tomatoverse_frontend');

console.log('🍅 =======================================');
console.log('🍅 Starting TOMATOVERSE All Services...');
console.log('🍅 =======================================');

const isWindows = process.platform === 'win32';
const npmCmd = isWindows ? 'npm.cmd' : 'npm';

// 1. Start Backend Stack (Preserved :5001 Sensor Bridge + :8000 FastAPI)
const backendProcess = spawn('node', [path.join(__dirname, 'start-backend.js')], {
  cwd: rootDir,
  stdio: 'inherit',
  shell: isWindows
});

// 2. Start TOMATOVERSE Frontend on port 3000 (replacing legacy Agriverse frontend entrypoint)
let frontendProcess = null;
setTimeout(() => {
  console.log('🚀 Starting TOMATOVERSE Frontend (Port 3000)...');
  frontendProcess = spawn(npmCmd, ['run', 'dev', '--', '--port', '3000', '--host'], {
    cwd: frontendDir,
    stdio: 'inherit',
    shell: true,
    env: { ...process.env, PORT: '3000' }
  });
}, 2000);

setTimeout(() => {
  console.log('\n============================================================');
  console.log('🍅 TOMATOVERSE is now running!');
  console.log('👉 Open in browser:     http://localhost:3000');
  console.log('⚡ FastAPI Backend:     http://localhost:8000/docs');
  console.log('📡 Preserved Sensor:    http://localhost:5001/api/telemetry/latest');
  console.log('============================================================\n');
}, 6000);

function shutdown() {
  for (const proc of [backendProcess, frontendProcess]) {
    if (!proc || proc.killed) continue;
    try {
      if (isWindows) {
        spawn('taskkill', ['/pid', String(proc.pid), '/f', '/t']);
      } else {
        proc.kill('SIGINT');
      }
    } catch (e) {}
  }
  setTimeout(() => process.exit(0), 800);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
