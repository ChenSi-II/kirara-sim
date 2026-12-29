package recorded

import (
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

func TestRecordedCodaVariants(t *testing.T) {
	// BV1hUuo6uE3i 01:30–01:35. Repeatability includes the particles
	// received by the team, not just which model scheduled an attack.
	for _, tc := range []struct {
		name                   string
		recast, duration, end  int
		plume, wing, particles []int
	}{
		{"EE", 46, 82, 1291, []int{161, 397, 631, 865, 1098}, []int{271, 507, 742, 976, 1207}, []int{28}},
		{"delayed", 133, 84, 1297, []int{224, 414, 631, 863, 1098}, []int{307, 505, 736, 975, 1207}, []int{28}},
		{"QE", 109, 82, 1270, []int{201, 391, 610, 844, 1077}, []int{284, 485, 720, 953, 1188}, []int{125}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			c, ch, hits := setupTiming(t, 1)
			ch.ParticleDelay = 0
			var seen []int
			c.Events.Subscribe(event.OnParticleReceived, func(args ...any) {
				if args[0].(character.Particle).Num != 5 {
					t.Error("expected five particles")
				}
				seen = append(seen, c.F)
			}, "coda-particles")
			if tc.name == "QE" {
				ch.Burst(nil)
			} else {
				ch.Skill(nil)
			}
			tickTo(c, tc.recast)
			if ch.Charges(action.ActionSkill) != 1 || ch.Cooldown(action.ActionSkill) != 0 {
				t.Fatal("Coda unavailable")
			}
			a, err := ch.Skill(nil)
			if err != nil || a.AnimationLength != tc.duration {
				t.Fatalf("bad Coda length %d (%v)", a.AnimationLength, err)
			}
			tickTo(c, tc.end-1)
			if !ch.StatusIsActive(doubleKey) {
				t.Fatal("double ended too soon")
			}
			if ch.StatusExpiry(doubleKey) != tc.end {
				t.Fatal("unexpected expiry")
			}
			tickTo(c, tc.end+1)
			if ch.StatusIsActive(doubleKey) {
				t.Fatal("double outlived recording")
			}
			assertFrames(t, hits["Dance Double Plume"], tc.plume)
			assertFrames(t, hits["Dance Double Wing"], tc.wing)
			assertFrames(t, seen, tc.particles)
		})
	}
}

func TestBurstRefreshPreservesRecipients(t *testing.T) {
	for _, cons := range []int{0, 1, 6} {
		c, ch, _ := setupTiming(t, cons)
		ch.Skill(nil)
		tickTo(c, 46)
		ch.Skill(nil)
		tickTo(c, 128)
		c.Player.SetActive(1)
		tickTo(c, 450)
		before := ch.splendor
		if before[1] != map[int]int{0: 4, 1: 6, 6: 6}[cons] {
			t.Fatalf("C%d transferred %v", cons, before)
		}
		c.Player.SetActive(0)
		ch.Burst(nil)
		tickTo(c, 560)
		if ch.splendor != before || !ch.StatusIsActive("odette-double-enhanced") {
			t.Fatalf("refresh changed the double: %v -> %v", before, ch.splendor)
		}
		ch.ResetActionCooldown(action.ActionSkill)
		if ready, _ := ch.ActionReady(action.ActionSkill, nil); ready || ch.Charges(action.ActionSkill) != 0 || ch.Cooldown(action.ActionSkill) != 394 {
			t.Fatal("E1 cooldown reset bypassed the 908f Coda cooldown")
		}
		tickTo(c, 1060)
		ch.Skill(nil)
		tickTo(c, 1090)
		if ch.splendor[1] != 0 || ch.splendor[0] != before[1] {
			t.Fatal("fresh summon did not reset stacks")
		}
	}
}
