const {base,local}=require('./experiment.cjs');const clone=x=>JSON.parse(JSON.stringify(x));
(async()=>{
 let b=base();b.i.weapon='dragonsbane';b.i.rolls={em:12,er:20};let o={zibaiQ:true};
 for(const cr of [9,11,15,17]){let a=clone(b);a.z.rolls={cr,cd:24-cr,'def%':8};await local('S-zcr'+cr,a,o)}
 for(const cr of [12,15,21,24]){let a=clone(b);a.l.rolls={cr,cd:24-cr,'def%':8};await local('S-lcr'+cr,a,o)}
 for(const def of [0,4,12,16]){let a=clone(b);const crit=32-def;a.z.rolls={cr:Math.min(15,crit),cd:Math.max(0,crit-15),'def%':def};if(crit>24)continue;await local('S-zdef'+def,a,o)}
 for(const er of [12,14,16,18,22]){let a=clone(b);a.i.rolls={em:Math.min(12,32-er),er,cr:Math.max(0,20-er)};await local('S-ier'+er,a,o)}
 for(const er of [0,4,8,10,12]){let a=clone(b);a.c.rolls={cr:10,cd:Math.min(14,22-er),er,'hp%':32-10-Math.min(14,22-er)-er};await local('S-cer'+er,a,o)}
 for(const em of [4,8,12]){let a=clone(b);a.z.rolls={cr:15,cd:9-em,em,'def%':8};if(a.z.rolls.cd<0)continue;await local('S-zem'+em,a,o)}
 for(const geo of [true]){let a=clone(b);a.z.mains=['def','geo','cd'];await local('S-zgeocup',a,o);a=clone(b);a.l.mains=['def','geo','cd'];await local('S-lgeocup',a,o)}
 for(const em of [true]){let a=clone(b);a.z.mains=['em','def','cd'];await local('S-zemsands',a,o);a=clone(b);a.l.mains=['em','def','cd'];await local('S-lemsands',a,o)}
})().catch(e=>{console.error(e);process.exitCode=1});
