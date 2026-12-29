package main

import (
	"context"
	"math"
	"strings"
	"testing"

	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/simulator"
)

const iceParty = `
options iteration=4 duration=120 swap_delay=12 hitlag=true;
target lvl=100 resist=0.1;
energy every interval=360,361 amount=1;
ganyu char lvl=100/100 cons=2 talent=10,10,10;
ganyu add weapon="amosbow" refine=1 lvl=90/90;
ganyu add set="blizzardstrayer" count=4;
ganyu add stats atk=311 atk%=.86272 cd=1.6 cr=1.2 cryo%=.466;
pingmo char lvl=90/90 cons=0 talent=10,10,10;
pingmo add weapon="favoniuslance" refine=5 lvl=90/90;
qingping char lvl=90/90 cons=6 talent=10,10,10;
qingping add weapon="skywardatlas" refine=1 lvl=90/90;
escoffier char lvl=90/90 cons=0 talent=10,10,10;
escoffier add weapon="favoniuslance" refine=5 lvl=90/90;
active escoffier;
escoffier skill;
pingmo skill[particles=4,particle_delay=100], burst, attack:3;
qingping skill[particles=4,particle_delay=100], attack, burst;
ganyu skill, burst;
while 1 { ganyu aim; }
`

func TestTrialMatchesSimulator(t *testing.T) {
	// The standard worker has the full aggregator set. The dashboard uses a
	// persistent runner and a few listeners, which must not perturb damage.
	file := ast.NewFile()
	cfg, actions, err := simulator.Parse(file, iceParty)
	if err != nil {
		t.Fatal(err)
	}
	seeds := []int64{412000, 412001, 412002, 412003}
	standard, err := simulator.RunWithSeededConfig(context.Background(), file, iceParty, cfg, actions, seeds)
	if err != nil {
		t.Fatal(err)
	}
	req := request{Config: iceParty, N: len(seeds), Seed: seeds[0], Goal: "freeze", Detail: true, PerMember: true}
	out, err := trial(req)
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(out.Mean-standard.Statistics.DPS.GetMean()) > 1e-6 {
		t.Fatalf("standard %.9f vs batch %.9f", standard.Statistics.DPS.GetMean(), out.Mean)
	}
	if len(out.Values) != 4 || out.Eligible != out.Hits || out.Success <= 0 || out.Success > out.Hits ||
		out.Members[0].Excess <= 0 || out.Members[0].Bursts != 4 || out.RiteFrames <= 0 || out.RiteFrames > 120*60*4 {
		t.Fatalf("bad diagnostic values: %+v", out)
	}
	// The neutral particle is delivered on the tick after each 360-frame
	// timer. The 20th delivery would occur after this fixed 120-second run.
	if out.Trace == nil || out.Trace.ParticleCount != 19*req.N || len(out.Trace.Drops) != 19 {
		t.Fatalf("unexpected neutral particle deliveries: %+v", out.Trace)
	}
	for i, frame := range out.Trace.Drops {
		if expected := (i+1)*360 + 1; frame != expected {
			t.Fatalf("drop %d reached frame %d, expected %d", i+1, frame, expected)
		}
	}
	field := 0
	total := 0.
	for _, m := range out.Members {
		field += m.Field
		if m.Field <= 0 {
			t.Fatal("missing field time for a party member")
		}
		sum := 0.
		for _, dmg := range m.Sources {
			sum += dmg
		}
		if math.Abs(m.Damage-sum) > 1e-6 || sum <= 0 {
			t.Fatal("skill damage does not add up")
		}
		total += sum
	}
	if field != 7200*req.N || out.Members[0].Field < 3600*req.N || out.Members[1].Normals != 3*req.N {
		t.Fatalf("invalid activity counts: %d, %+v", field, out.Members)
	}
	if math.Abs(out.Mean-total/(120*4)) > 1e-6 {
		t.Fatal("team total does not match")
	}
	for i, v := range out.Values {
		var sum float64
		frames := 0
		for _, m := range out.Members {
			sum += m.DPSValues[i]
			frames += m.FieldValues[i]
		}
		if math.Abs(sum-v) > 1e-6 || frames != 7200 {
			t.Fatalf("sample %d: got %.9f DPS over %d frames, want %.9f over 7200", i, sum, frames, v)
		}
	}
	req.Detail = false
	req.PerMember = false
	again, err := trial(req)
	if err != nil || again.Mean != out.Mean || again.SD != out.SD || len(again.Values) != 0 ||
		len(again.Members[0].FieldValues) != 0 || len(again.Members[0].DPSValues) != 0 {
		t.Fatalf("summary and full modes diverge: %v", err)
	}
}

func TestTrialErrorsAreIsolated(t *testing.T) {
	for _, req := range []request{
		{Config: iceParty, N: 0}, {Config: iceParty, N: 10001}, {Config: iceParty, N: 3, Focus: 4},
		{Config: "invalid;", N: 1}, {Config: strings.Replace(iceParty, "duration=120", "duration=900", 1), N: 1},
		{Config: "options duration=8; target lvl=100; active ganyu;", N: 1},
	} {
		if _, err := trial(req); err == nil {
			t.Errorf("accepted invalid request: %+v", req)
		}
	}
	q := request{Config: iceParty, N: 1, Seed: 11}
	good, err := trial(q)
	if err != nil || good.N != 1 || good.SD != 0 || good.Mean <= 0 {
		t.Fatalf("next trial failed: %v", err)
	}
}
