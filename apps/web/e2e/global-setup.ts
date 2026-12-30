import { execSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

/** Seed the synthetic demo clinic (idempotent) into the database the API uses. */
export default function globalSetup(): void {
  const apiDir = resolve(dirname(fileURLToPath(import.meta.url)), '../../api');
  execSync(`uv --directory "${apiDir}" run python -m clinicflow_api.seed`, { stdio: 'inherit' });
}
