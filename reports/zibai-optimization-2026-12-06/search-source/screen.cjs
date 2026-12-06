const {base,local}=require('./experiment.cjs');
(async()=>{
 let b=base();b.i.rolls={em:12,er:20};
 await local('L00-initial-optional',b,{});
 await local('L01-columbina-er',(()=>{let a=structured(b);a.c.mains=['er','hp','cd'];a.c.rolls={cr:10,cd:14,'hp%':8};return a})(),{});
 await local('L02-favonius-bow',(()=>{let a=structured(b);a.l.weapon='favoniuswarbow';a.l.rolls={cr:18,cd:6,'def%':8};return a})(),{});
 await local('L03-favonius-lance',(()=>{let a=structured(b);a.i.weapon='favoniuslance';a.i.rolls={em:12,cr:10,er:10};return a})(),{});
 await local('L04-dragonsbane',(()=>{let a=structured(b);a.i.weapon='dragonsbane';return a})(),{});
 await local('L05-zibai-q',b,{zibaiQ:true});
 await local('L06-zibai-aqae',b,{axis:'aqae'});
 await local('L07-shorter-na',b,{normals:3});
 await local('L08-longer-na',b,{normals:5});
 await local('L09-linnea-5tap',b,{taps:5});
 await local('L10-order-lci',b,{order:['l','c','i']});
 await local('L11-illuga-qe',b,{illugaQE:true});
})().catch(e=>{console.error(e);process.exitCode=1});
function structured(x){return JSON.parse(JSON.stringify(x))}
