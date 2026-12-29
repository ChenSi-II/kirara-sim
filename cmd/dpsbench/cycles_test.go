package main

import (
	"context"
	"math"
	"strings"
	"testing"
)

func checkCycles(t *testing.T, r *result, p preset) {
	t.Helper()
	if len(r.Cycles) == 0 {
		t.Fatal("missing rotation windows")
	}
	for _, w := range r.Cycles {
		if w.Sample < 1 || w.Sample > r.N || w.Start < 0 || w.Start >= w.End || w.End > duration*60 {
			t.Fatal("invalid rotation boundary")
		}
		total := 0.0
		for _, d := range w.Members {
			total += d
		}
		if math.Abs(total-w.Damage) > .001 {
			t.Fatal("member damage crossed a rotation boundary")
		}
	}
	w := selectRotation(r.Cycles, p.Required)
	if w == nil {
		t.Log("no fully cast rotation with synthetic gear")
		return
	}
	if !w.complete(p.Required) {
		t.Fatal("partial rotation selected")
	}
}

func TestSelectFullPass(t *testing.T) {
	required := presets[0].Required
	early := rotation{Start: 0, End: 1300, Moves: required, Damage: 99000}
	mid := rotation{Start: 2900, End: 4200, Moves: required, Damage: 40000}
	late := rotation{Start: 4900, End: 6200, Moves: required, Damage: 90000}
	missedQ, missedE, missedCombo := mid, mid, mid
	missedQ.Moves[1].Burst--
	missedE.Moves[2].Skill--
	missedCombo.Moves[0].Charge--
	missed := []rotation{missedQ, missedE, missedCombo}
	if selectRotation(missed, required) != nil {
		t.Fatal("accepted a missing cast")
	}
	if got := selectRotation(append(missed, early), required); got == nil || *got != early {
		t.Fatal("expected explicit opening fallback")
	}
	if got := selectRotation(append(missed, early, late, mid), required); got == nil || *got != mid {
		t.Fatal("did not select the central complete window")
	}
}

func TestPartialRotation(t *testing.T) {
	p := presets[0]
	config, err := configFor(p, synthetic(p), false, [4]float64{})
	if err != nil {
		t.Fatal(err)
	}
	prefix, _, _ := strings.Cut(config, "while 1 {")
	for _, body := range []string{
		"raidenshogun skill; wait(1);",
		p.Rotation + "\nwhile 1 { wait(60); }",
		"raidenshogun burst; bennett skill; xiangling skill; xingqiu skill;",
	} {
		r, err := trial(request{Config: prefix + "while 1 {\n" + body + "\n}", N: 2, Seed: 123, Cycles: p.Anchor})
		if err != nil {
			t.Fatal(err)
		}
		if selectRotation(r.Cycles, p.Required) != nil {
			t.Fatal("partial or nested loop counted as a full rotation")
		}
	}
}

func TestRotationReplay(t *testing.T) {
	p := presets[0]
	config, err := configFor(p, synthetic(p), false, [4]float64{})
	if err != nil {
		t.Fatal(err)
	}
	r, err := trial(request{Config: config, N: 4, Seed: 450, Cycles: p.Anchor})
	if err != nil {
		t.Fatal(err)
	}
	selected := selectRotation(r.Cycles, p.Required)
	if selected == nil || selected.Start <= 0 {
		t.Fatal("missing later rotation")
	}
	o := &observation{}
	if err := traceRotation(context.Background(), config, p.Anchor, 450, *selected, o); err != nil {
		t.Fatal(err)
	}
	counts := make([]int, len(o.Hits))
	for _, h := range o.Timeline {
		if h.Frame <= selected.Start || h.Frame > selected.End {
			t.Fatal("hit outside rotation")
		}
		counts[h.Group]++
	}
	for i, h := range o.Hits {
		if h.Count != counts[i] {
			t.Fatal("replay includes hits from another interval")
		}
	}
	m := measure(r, nil, p)
	sum := 0.
	for _, d := range m.Damage {
		sum += d
	}
	if math.Abs(sum-r.Mean) > .001 {
		t.Fatal("incorrect encounter duration")
	}
}
