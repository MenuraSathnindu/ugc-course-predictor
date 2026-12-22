#!/usr/bin/env node
// PostToolUse hook (Edit|Write): format the file that was just written.
//   .ts .tsx .json .md -> Prettier (repo root config, respects .prettierignore)
//   .py                -> `uv run ruff format` (pipeline/ config)
// Never blocks Claude: always exits 0 and only reports problems on stderr.
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'

const PRETTIER_EXTS = new Set(['.ts', '.tsx', '.json', '.md'])

function readInput() {
  try {
    return JSON.parse(readFileSync(0, 'utf8'))
  } catch {
    return {}
  }
}

const input = readInput()
const filePath = input?.tool_input?.file_path
if (typeof filePath !== 'string' || !existsSync(filePath)) process.exit(0)

const projectDir = process.env.CLAUDE_PROJECT_DIR || input.cwd || process.cwd()
const ext = path.extname(filePath).toLowerCase()

function run(cmd, args, cwd) {
  const result = spawnSync(cmd, args, { cwd, encoding: 'utf8' })
  if (result.error) {
    process.stderr.write(`format hook: could not run ${cmd}: ${result.error.message}\n`)
  } else if (result.status !== 0) {
    process.stderr.write(`format hook: ${cmd} failed for ${filePath}\n${result.stderr ?? ''}`)
  }
}

if (PRETTIER_EXTS.has(ext)) {
  const prettierBin = path.join(projectDir, 'node_modules', 'prettier', 'bin', 'prettier.cjs')
  if (existsSync(prettierBin)) {
    run(process.execPath, [prettierBin, '--write', '--log-level', 'warn', filePath], projectDir)
  }
} else if (ext === '.py') {
  const pipelineDir = path.join(projectDir, 'pipeline')
  const cwd = path.resolve(filePath).startsWith(path.resolve(pipelineDir) + path.sep)
    ? pipelineDir
    : projectDir
  run('uv', ['run', '--project', pipelineDir, 'ruff', 'format', '--quiet', filePath], cwd)
}

process.exit(0)
