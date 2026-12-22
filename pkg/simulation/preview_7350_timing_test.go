package simulation_test

import (
	"slices"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

func TestPreview7350AttackTiming(t *testing.T) {
	for _, tt := range []struct {
		name       string
		key        keys.Char
		speed      float64
		hitlag     bool
		params     map[string]int
		next, hits []int
	}{
		{"polearm", keys.Pingmo, 0, false, nil, []int{20, 17, 31, 41, 66}, []int{14, 33, 48, 54, 60, 95, 135}},
		{"polearm-hitlag", keys.Pingmo, 0, true, nil, []int{26, 23, 37, 47, 74}, []int{14, 39, 60, 66, 72, 113, 159}},
		{"polearm-speed", keys.Pingmo, .10, false, nil, []int{18, 16, 28, 37, 60}, []int{13, 30, 44, 50, 55, 87, 123}},
		{"catalyst", keys.Qingping, 0, false, nil, []int{26, 36, 73}, []int{24, 52, 108}},
		{"catalyst-speed", keys.Qingping, .10, false, nil, []int{24, 33, 66}, []int{23, 49, 100}},
		{"instant", keys.Qingping, 0, false, map[string]int{"travel": 0}, []int{26, 36, 73}, []int{14, 42, 98}},
		{"long-flight", keys.Qingping, 0, false, map[string]int{"travel": 23}, []int{26, 36, 73}, []int{37, 65, 121}},
	} {
		t.Run(tt.name, func(t *testing.T) {
			c := previewTeam(t, previewProfile(tt.key, 0))
			c.Combat.EnableHitlag, c.Combat.DefHalt = tt.hitlag, tt.hitlag
			ch := c.Player.ActiveChar()
			ch.BaseStats[attributes.AtkSpd] = tt.speed
			var hits []int
			c.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
				if args[0].(*info.AttackEvent).Info.AttackTag == attacks.AttackTagNormal {
					hits = append(hits, c.F)
				}
			}, "normal-timing")
			for i, delay := range tt.next {
				if err := c.Player.Exec(action.ActionAttack, tt.key, tt.params); err != nil {
					t.Fatal(err)
				}
				advancePreview(t, c, delay-1)
				if !c.Player.IsAnimationLocked(action.ActionAttack) {
					t.Fatalf("N%d ended early", i+1)
				}
				advancePreview(t, c, 1)
				if c.Player.IsAnimationLocked(action.ActionAttack) || !c.Player.CanQueueNextAction() {
					t.Fatalf("N%d still locked after %d frames", i+1, delay)
				}
			}
			if ch.NormalCounter != 0 || !slices.Equal(hits, tt.hits) {
				t.Fatalf("next index %d, hits %v, want %v", ch.NormalCounter, hits, tt.hits)
			}
		})
	}
}

func TestPreview7350ActionTiming(t *testing.T) {
	for _, tt := range []struct {
		key                                                keys.Char
		skillHit, toBurst, burstHit, toSwap                int
		charge, toNormal, toCharge, firstHit, linked, dash int
		collision, low, high, lowToNormal, highToNormal    int
	}{
		{key: keys.Pingmo, skillHit: 18, toBurst: 54, burstHit: 78, toSwap: 98,
			charge: 25, toNormal: 59, toCharge: 24, firstHit: 14, linked: 25, dash: 29,
			collision: 39, low: 45, high: 46, lowToNormal: 59, highToNormal: 58},
		{key: keys.Qingping, skillHit: 31, toBurst: 42, burstHit: 53, toSwap: 68,
			charge: 54, toNormal: 69, toCharge: 28, firstHit: 24, linked: 39, dash: 39,
			collision: 38, low: 44, high: 46, lowToNormal: 57, highToNormal: 59},
	} {
		t.Run(tt.key.String(), func(t *testing.T) {
			c := previewTeam(t, previewProfile(tt.key, 0))
			var hits []int
			c.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
				a := args[0].(*info.AttackEvent)
				if a.Info.Abil != "Qingping: Capture" {
					hits = append(hits, c.F)
				}
			}, "ability-timing")
			run := func(act action.Action, next action.Action, delay int, want ...int) {
				t.Helper()
				start := c.F
				hits = nil
				if err := c.Player.Exec(act, tt.key, map[string]int{"collision": 1}); err != nil {
					t.Fatal(err)
				}
				advancePreview(t, c, delay-1)
				if !c.Player.IsAnimationLocked(next) {
					t.Fatalf("%s to %s unlocked early", act, next)
				}
				advancePreview(t, c, 1)
				if c.Player.IsAnimationLocked(next) || !c.Player.CanQueueNextAction() {
					t.Fatalf("%s to %s still locked at %d", act, next, delay)
				}
				for i := range hits {
					hits[i] -= start
				}
				if !slices.Equal(hits, want) {
					t.Fatalf("%s hits at %v, want %v", act, hits, want)
				}
			}
			run(action.ActionCharge, action.ActionAttack, tt.toNormal, tt.charge)
			run(action.ActionAttack, action.ActionCharge, tt.toCharge, tt.firstHit)
			run(action.ActionCharge, action.ActionDash, tt.dash, tt.linked)
			advancePreview(t, c, 60)
			if err := c.Player.SetAirborne(player.AirborneXianyun); err != nil {
				t.Fatal(err)
			}
			run(action.ActionLowPlunge, action.ActionAttack, tt.lowToNormal, tt.collision, tt.low)
			if err := c.Player.SetAirborne(player.AirborneXianyun); err != nil {
				t.Fatal(err)
			}
			run(action.ActionHighPlunge, action.ActionAttack, tt.highToNormal, tt.collision, tt.high)
			run(action.ActionSkill, action.ActionBurst, tt.toBurst, tt.skillHit)
			run(action.ActionBurst, action.ActionSwap, tt.toSwap, tt.burstHit)
		})
	}
}
