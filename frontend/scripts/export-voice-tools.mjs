// Writes ../voice/client_tools.json (ElevenLabs "client tool" configs) from src/lib/voiceToolSpecs.js.
//   node scripts/export-voice-tools.mjs          -> write
//   node scripts/export-voice-tools.mjs --check  -> exit 1 if the JSON is out of date
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { SLOW_TOOLS, TOOL_SPECS } from '../src/lib/voiceToolSpecs.js'

const here = dirname(fileURLToPath(import.meta.url))
const out = resolve(here, '../../voice/client_tools.json')

const tools = TOOL_SPECS.map((t) => ({
  type: 'client',
  name: t.name,
  description: t.description,
  expects_response: true,
  response_timeout_secs: SLOW_TOOLS.includes(t.name) ? 60 : 20,
  ...(Object.keys(t.properties).length
    ? { parameters: { type: 'object', description: `Arguments for ${t.name}`, properties: t.properties, required: t.required } }
    : {}),
}))
// Every spec must have an implementation in voiceTools.js (checked textually: that file imports browser-only modules).
const impl = readFileSync(resolve(here, '../src/lib/voiceTools.js'), 'utf8')
const missing = TOOL_SPECS.filter((t) => !new RegExp(`\\n    ${t.name}: async`).test(impl)).map((t) => t.name)
if (missing.length) {
  console.error(`No implementation in voiceTools.js for: ${missing.join(', ')}`)
  process.exit(1)
}
const doc = {
  note: 'Generated from frontend/src/lib/voiceToolSpecs.js. scripts/setup_voice_agent.py creates/updates these as ElevenLabs client tools and attaches them to your agent. Do not edit by hand: run `npm run voice:tools`.',
  tools,
}
const text = JSON.stringify(doc, null, 2) + '\n'
if (process.argv.includes('--check')) {
  const cur = readFileSync(out, 'utf8')
  if (cur !== text) {
    console.error('voice/client_tools.json is out of date. Run: npm run voice:tools')
    process.exit(1)
  }
  console.log(`voice/client_tools.json is up to date (${tools.length} tools).`)
} else {
  writeFileSync(out, text)
  console.log(`wrote ${out} (${tools.length} tools)`)
}
