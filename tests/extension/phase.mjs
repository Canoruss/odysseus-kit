import assert from 'node:assert/strict';
import {phaseHint,stages} from '../../extension/strategy.js';
const field={id:7,label:'Código',actions:['type']};
const hint=(els,confirmed=[])=>phaseHint(stages('Abre Porto depois escreve 123 em Código'),1,1,confirmed,{els});
assert.match(hint([field]),/id=7/);
assert.equal(hint([field,{...field,id:8}]),undefined);
assert.equal(hint([field],[7]),undefined);
for(const props of [{secret:true},{occluded:true},{label:'Nome'},{actions:['click']}]) {
  assert.equal(hint([{...field,...props}]),undefined);
}
console.log('PASS phase hints for visible, unambiguous fields');
