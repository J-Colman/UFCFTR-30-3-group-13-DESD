// Validates every Camunda resource the way Camunda Modeler does before deployment:
//  - BPMN: bpmnlint recommended rules + Camunda 8 compatibility rules (camunda-compat)
//  - DMN : parses with dmn-moddle
//  - Forms: validated against the official form-js JSON schema
// Usage (from tools/):  npm install && npm run validate
const fs = require('fs');
const path = require('path');
const { Linter } = require('bpmnlint');
const NodeResolver = require('bpmnlint/lib/resolver/node-resolver');
const BM = require('bpmn-moddle'); const BpmnModdle = BM.BpmnModdle || BM.default || BM;
const { DmnModdle } = require('dmn-moddle');
const zeebe = require('zeebe-bpmn-moddle/resources/zeebe.json');
const Ajv = require('ajv');
const formSchema = require('@bpmn-io/form-json-schema/resources/schema.json');

const ROOT = path.join(__dirname, '..');
const TARGET = process.env.CAMUNDA_TARGET || 'camunda-cloud-8-10';
let problems = 0;

(async () => {
  for (const f of fs.readdirSync(path.join(ROOT, 'bpmn'))) {
    const { rootElement, warnings } = await new BpmnModdle({ zeebe }).fromXML(fs.readFileSync(path.join(ROOT, 'bpmn', f), 'utf8'));
    warnings.forEach(w => { problems++; console.log(`✗ ${f} parse: ${w.message}`); });
    const linter = new Linter({ config: { extends: ['bpmnlint:recommended', `plugin:camunda-compat/${TARGET}`] }, resolver: new NodeResolver() });
    const results = await linter.lint(rootElement);
    let n = 0;
    for (const [rule, reports] of Object.entries(results)) for (const r of reports) {
      if (r.category === 'error') { n++; console.log(`✗ ${f} ${rule} ${r.id}: ${r.message}`); }
      else console.log(`  ${f} warning: ${rule} ${r.id}: ${r.message}`);
    }
    problems += n; if (!n) console.log(`✓ ${f} (${TARGET}, no errors)`);
  }
  for (const f of fs.readdirSync(path.join(ROOT, 'dmn'))) {
    const { warnings } = await new DmnModdle().fromXML(fs.readFileSync(path.join(ROOT, 'dmn', f), 'utf8'), 'dmn:Definitions');
    problems += warnings.length; console.log(warnings.length ? `✗ ${f}: ${warnings.map(w => w.message)}` : `✓ ${f}`);
  }
  const validate = new Ajv({ allErrors: true, strict: false }).compile(formSchema);
  for (const f of fs.readdirSync(path.join(ROOT, 'forms'))) {
    const ok = validate(JSON.parse(fs.readFileSync(path.join(ROOT, 'forms', f), 'utf8')));
    if (!ok) { problems++; console.log(`✗ ${f}`, JSON.stringify(validate.errors)); } else console.log(`✓ ${f}`);
  }
  console.log(problems ? `${problems} problem(s)` : 'All Camunda resources are valid.');
  process.exit(problems ? 1 : 0);
})();
