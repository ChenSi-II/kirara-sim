package main

import (
	"math"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
)

type casts struct {
	Skill  int `json:"skill"`
	Burst  int `json:"burst"`
	Attack int `json:"attack,omitempty"`
	Charge int `json:"charge,omitempty"`
	Plunge int `json:"plunge,omitempty"`
	Aim    int `json:"aim,omitempty"`
}

type rotation struct {
	Sample  int        `json:"sample"`
	Start   int        `json:"start"`
	End     int        `json:"end"`
	Moves   [4]casts   `json:"moves"`
	Damage  float64    `json:"damage"`
	Members [4]float64 `json:"members"`
}

func (w rotation) complete(required [4]casts) bool {
	for i, m := range w.Moves {
		goal := required[i]
		if m.Skill+m.Burst == 0 || m.Skill < goal.Skill || m.Burst < goal.Burst ||
			m.Attack < goal.Attack || m.Charge < goal.Charge || m.Plunge < goal.Plunge || m.Aim < goal.Aim {
			return false
		}
	}
	return true
}

// Select by time only. A lucky crit sequence must not win a place in the replay.
func selectRotation(windows []rotation, required [4]casts) *rotation {
	var chosen *rotation
	best := math.Inf(1)
	for i, w := range windows {
		if !w.complete(required) {
			continue
		}
		distance := math.Abs(float64(w.Start + w.End - duration*60))
		if w.Start == 0 {
			distance += duration * 60
		}
		if distance < best {
			chosen, best = &windows[i], distance
		}
	}
	return chosen
}

// Guarded scripts can take several passes between two driver Bursts. Close
// after the driver's combo, even on a missed support visit. This prevents
// polling or a missing cast from joining two different damage windows.
func (r *result) observeCycles(c *core.Core, e *eval.Eval, sample int, anchor string) {
	root, ok := e.AST.(*ast.BlockStmt)
	if !ok || len(root.List) != 1 {
		return
	}
	outer, ok := root.List[0].(*ast.WhileStmt)
	if !ok {
		return
	}
	var moves [4]casts
	anchored := false
	c.Events.Subscribe(event.OnActionExec, func(args ...any) {
		actor, button := args[0].(int), args[1].(action.Action)
		m := &moves[actor]
		if actor == 0 && button.String() == anchor {
			anchored = true
		}
		switch button {
		case action.ActionSkill, action.ActionSpecialSkill:
			m.Skill++
		case action.ActionBurst:
			m.Burst++
		case action.ActionAttack:
			m.Attack++
		case action.ActionCharge:
			m.Charge++
		case action.ActionHighPlunge, action.ActionLowPlunge:
			m.Plunge++
		case action.ActionAim:
			m.Aim++
		}
	}, "rotation-casts")
	start := 0
	total := 0.0
	var prior [4]float64
	for i := range prior {
		prior[i] = r.Members[i].Damage
	}
	e.OnWhileEnd = func(loop *ast.WhileStmt) {
		if loop != outer || !anchored {
			return
		}
		anchored = false
		pass := rotation{Sample: sample + 1, Start: start, End: c.F, Moves: moves, Damage: c.Combat.TotalDamage - total}
		full := c.F > start && pass.Damage > 0
		for i, m := range moves {
			full = full && m.Skill+m.Burst > 0
			pass.Members[i] = r.Members[i].Damage - prior[i]
			prior[i] = r.Members[i].Damage
		}
		if full {
			r.Cycles = append(r.Cycles, pass)
		}
		start, total, moves = c.F, c.Combat.TotalDamage, [4]casts{}
	}
}
