package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"math"
	"sync"
	"testing"

	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/simulation"
	"github.com/genshinsim/gcsim/pkg/simulator"
)

func TestTraceRecordsApplicationBeforeReaction(t *testing.T) {
	const config = `
options duration=25;
target lvl=90 resist=.1;
xingqiu char lvl=90/90 cons=6 talent=10,10,10;
xingqiu add weapon="dullblade" refine=1 lvl=90/90;
sucrose char lvl=90/90 cons=6 talent=10,10,10;
sucrose add weapon="apprenticesnotes" refine=1 lvl=90/90;
hutao char lvl=90/90 cons=0 talent=10,10,10;
hutao add weapon="beginnersprotector" refine=1 lvl=90/90;
active xingqiu;
xingqiu skill, burst;
sucrose skill, attack;
hutao skill, attack:2, charge, jump, attack:2, charge, jump;
`
	file := ast.NewFile()
	cfg, program, err := simulator.Parse(file, config)
	if err != nil {
		t.Fatal(err)
	}
	c, err := simulation.NewCore(42, false, cfg)
	if err != nil {
		t.Fatal(err)
	}
	ev, err := eval.NewEvaluator(file, program, c)
	if err != nil {
		t.Fatal(err)
	}
	sim, err := simulation.New(cfg, ev, c)
	if err != nil {
		t.Fatal(err)
	}
	var output bytes.Buffer
	trace := &reactionTrace{out: bufio.NewWriter(&output)}
	collector, err := trace.newCollector(c)
	if err != nil {
		t.Fatal(err)
	}
	stats, err := sim.Run()
	if err != nil {
		t.Fatal(err)
	}
	collector.Flush(c, &stats)
	if err := trace.finish(1); err != nil {
		t.Fatal(err)
	}
	var run traceIteration
	if err := json.Unmarshal(output.Bytes(), &run); err != nil {
		t.Fatal(err)
	}
	var damage float64
	var vape, swirl, noApplication bool
	for _, h := range run.Hits {
		damage += h.Damage
		if h.Actor == "hutao" && h.Source == "Charge Attack" && h.Amp == "vaporize" && h.Applied && len(h.Before) > 0 && h.Before[0] == "hydro" {
			vape = true
		}
		if h.Actor == "sucrose" && h.Applied && h.OnField && len(h.Swirls) > 0 && h.Swirls[0] == "hydro" {
			swirl = true
		}
		if h.Actor == "xingqiu" && !h.Applied && h.Damage > 0 {
			noApplication = true
		}
	}
	if !vape || !swirl || !noApplication || math.Abs(stats.TotalDamage-damage) > 1e-6 {
		t.Fatalf("vape=%v swirl=%v hit without application=%v, damage=%g vs %g; hits=%+v", vape, swirl, noApplication, damage, stats.TotalDamage, run.Hits)
	}
}

func TestReactionTraceParallelIterations(t *testing.T) {
	var output bytes.Buffer
	trace := &reactionTrace{out: bufio.NewWriter(&output)}
	var workers sync.WaitGroup
	for i := range 12 {
		workers.Go(func() {
			run := traceIteration{trace: trace, Seed: uint64(i)}
			run.Flush(nil, nil)
		})
	}
	workers.Wait()
	if err := trace.finish(12); err != nil {
		t.Fatal(err)
	}
	seen := make(map[uint64]bool)
	for line := range bytes.Lines(output.Bytes()) {
		var run traceIteration
		if err := json.Unmarshal(line, &run); err != nil {
			t.Fatal(err)
		}
		seen[run.Seed] = true
	}
	if len(seen) != 12 {
		t.Fatal(seen)
	}
}
