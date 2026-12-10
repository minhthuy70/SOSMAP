/**
 * Unit tests for SOSMAP AI Frontend Engine (ai-engine.js) & Config
 * Run with: node tests/ai-frontend.test.js
 */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const config = require('../config.js');
const aiEngine = require('../ai-engine.js');

function runAiFrontendTests() {
  console.log('Running SOSMAP AI Frontend Tests...');

  // 1. Config checks
  assert.strictEqual(config.FEATURE_FLAGS.ENABLE_AI_ASSISTANT, true, 'AI Assistant feature flag should be enabled');
  assert.ok(config.AI_CONFIG && config.AI_CONFIG.MULTIMODAL_ENDPOINT, 'AI_CONFIG should define MULTIMODAL_ENDPOINT');

  // 2. Official fallback responses (fire, medical, flood, traffic, general)
  const fireRes = aiEngine.buildOfficialFallbackResponse('Cháy chung cư có nhiều khói xử lý sao?', [], 'offline');
  assert.ok(fireRes.content.includes('114'), 'Fire guidance must reference hotline 114');
  assert.ok(Array.isArray(fireRes.sources) && fireRes.sources.length >= 1, 'Fire guidance must include official source citation');

  const firstAidRes = aiEngine.buildOfficialFallbackResponse('Sơ cứu người bị đuối nước thế nào?', [], 'offline');
  assert.ok(firstAidRes.content.includes('115'), 'First aid guidance must reference hotline 115');
  assert.ok(firstAidRes.content.includes('KHÔNG dốc ngược'), 'Drowning guidance must warn against holding upside down');

  const floodRes = aiEngine.buildOfficialFallbackResponse('Ứng phó ngập lụt và sạt lở đất', [], 'offline');
  assert.ok(floodRes.content.includes('112'), 'Disaster guidance must reference hotline 112');

  const trafficRes = aiEngine.buildOfficialFallbackResponse('Tai nạn giao thông trên quốc lộ', [], 'offline');
  assert.ok(trafficRes.content.includes('113') && trafficRes.content.includes('115'), 'Traffic guidance must reference 113 and 115');

  // 3. HTML & JS integration sanity checks
  const rootDir = path.resolve(__dirname, '..');
  const html = fs.readFileSync(path.join(rootDir, 'index.html'), 'utf8');
  assert.ok(html.includes('id="ai-section"'), 'index.html must include #ai-section');
  assert.ok(html.includes('data-section="ai-assistant"'), 'index.html must include AI navbar link');
  assert.ok(html.includes('ai-assistant.css'), 'index.html must link ai-assistant.css');
  assert.ok(html.includes('ai-engine.js') && html.includes('ai-assistant.js'), 'index.html must load ai-engine.js and ai-assistant.js');
  assert.ok(html.includes('id="aiStatImages"'), 'index.html must display book_images stat box');
  const aiJs = fs.readFileSync(path.join(rootDir, 'ai-assistant.js'), 'utf8');
  assert.ok(aiJs.includes('ai-source-media') && aiJs.includes('s.image_url'), 'ai-assistant.js must render MinerU image_url citations');

  // 4. Syntax verification across all frontend scripts (prevents regressions like unclosed template literals)
  ['config.js', 'script.js', 'ai-engine.js', 'ai-assistant.js', 'service-worker.js'].forEach((fname) => {
    const src = fs.readFileSync(path.join(rootDir, fname), 'utf8');
    new vm.Script(src, { filename: fname });
  });

  console.log('✅ All SOSMAP AI Frontend tests passed!');
}

runAiFrontendTests();
