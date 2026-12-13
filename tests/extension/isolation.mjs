import assert from 'node:assert/strict'
import {profiles,haikuGuidance,guidedModel} from '../../extension/strategy.js'
const models=['haiku','opus','sonnet'].map(id=>({id,label:id}))
let count=0
for(const p of profiles(models)){
 for(const complex of [true,false])for(const conflict of [true,false])for(const failures of [0,1,2,3]){
  const r={failures,conflict}
  for(const flag of [complex,false]){
   const guided=haikuGuidance(p.id,r,flag)
   const actual=guidedModel(p,r,flag)
   assert.equal(guided,actual==='haiku')
   count++
   Object.assign(r,{failures:0,conflict:false})
  }
 }
}
for(const m of ['claude-sonnet-5-5','claude-opus-5-5','auto','other'])assert.equal(haikuGuidance(m,{},false),false)
assert.equal(haikuGuidance('claude-haiku-5-5',{},true),true)
console.log('PASS',count,'profile decisions and 5 direct modes')
