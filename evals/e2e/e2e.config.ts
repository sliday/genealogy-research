import { acp, claudeCode, codex } from '@e2e-dev/acp';
import { web } from '@e2e-dev/web';
import type { E2EConfig, StepExecutor } from 'e2e';

const agent = process.env.REPORT_AGENT;
function executor(name: string): StepExecutor {
  switch (name) {
    case 'codex': return codex({ env: { OPENAI_API_KEY: '', CODEX_API_KEY: '' } });
    case 'claude': return claudeCode({ env: { ANTHROPIC_API_KEY: '' } });
    case 'agy': return acp({ command: 'agy', args: ['acp', '--disable-telemetry'] });
    case 'kimi': return acp({ command: 'kimi', args: ['acp'] });
    default: throw new Error('Set REPORT_AGENT to codex, claude, agy or kimi.');
  }
}

const app = {
  url: 'http://127.0.0.1:0',
  command: { executable: process.execPath, args: ['report.mjs', '{port}'] },
};

export default {
  workers: 1,
  retries: 0,
  cache: 'off',
  targets: [
    { name: 'desktop', engine: web({ viewport: { width: 1280, height: 900 } }), app },
    ...agent ? [] : [{ name: 'phone', engine: web({ viewport: { width: 390, height: 844 } }), app }],
  ],
  ...agent ? { agents: { default: { executor: executor(agent) } } } : {},
} satisfies E2EConfig;
