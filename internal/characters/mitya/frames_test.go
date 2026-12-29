package mitya

import (
	"slices"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

func TestSteadyCoreAndBurstTimelines(t *testing.T) {
	c, ch, hits := setupTiming(t, 0)
	e, err := ch.Skill(nil)
	if err != nil || e.Frames(action.ActionSwap) != 34 {
		t.Fatalf("tap E: %v, %v", e, err)
	}
	advanceTo(t, c, 78)
	for range 4 {
		ch.addBeacon()
	}
	q, err := ch.Burst(nil)
	if err != nil || q.Frames(action.ActionSwap) != 114 {
		t.Fatalf("steady Q: %v, %v", q, err)
	}
	advanceTo(t, c, 1400)
	ch.addBeacon()
	advanceTo(t, c, 1650)
	for name, want := range map[string][]int{
		"Variable Detection":     {27},
		"Theory of Gradation":    {202},
		"Steady Core Beacon":     {247, 247, 247},
		"Steady Core":            {116, 205, 293, 382, 471, 560, 649, 737, 826, 915, 1004, 1093, 1182, 1270, 1359, 1448, 1537},
		"Steady Core Detonation": {1602},
	} {
		if !slices.Equal(hits[name], want) {
			t.Errorf("%s hit at %v, want %v", name, hits[name], want)
		}
	}
}

func TestSteadyRecastReplacesCoreWithoutMovingDetonation(t *testing.T) {
	c, ch, hits := setupTiming(t, 0)
	ch.Skill(nil)
	advanceTo(t, c, 1106)
	for range 4 {
		ch.addBeacon()
	}
	if ok, _ := ch.ActionReady(action.ActionSkill, nil); !ok {
		t.Fatal("E still on cooldown at 1106")
	}
	clear(hits)
	ch.Skill(nil)
	advanceTo(t, c, 1106+500)
	for name, want := range map[string][]int{
		"Variable Detection":     {32},
		"Steady Core Detonation": {48},
		"Steady Core":            {117, 204, 291, 379, 468},
	} {
		for i := range want {
			want[i] += 1106
		}
		if !slices.Equal(hits[name], want) {
			t.Errorf("%s hit at %v, want %v", name, hits[name], want)
		}
	}
}

func TestOverloadedChargeFrames(t *testing.T) {
	for _, tc := range []struct {
		name                string
		cons, start, direct int
		hits                []int
		end                 int
	}{
		{"single", 0, 1, 32, []int{85}, 100},
		{"four plus one", 0, 4, 29, []int{69, 87, 107, 131, 158}, 173},
		{"five plus one", 1, 5, 31, []int{71, 88, 106, 124, 144, 173}, 188},
	} {
		t.Run(tc.name, func(t *testing.T) {
			c, ch, hits := setupTiming(t, tc.cons)
			e, err := ch.Skill(map[string]int{"hold": 1})
			if err != nil || e.Frames(action.ActionSwap) != 51 {
				t.Fatalf("hold E: %v, %v", e, err)
			}
			for ch.beaconCount() < tc.start {
				ch.addBeacon()
			}
			if err := c.Player.Exec(action.ActionCharge, keys.Mitya, nil); err != nil {
				t.Fatal(err)
			}
			if tc.start > 1 {
				c.Tasks.Add(ch.addBeacon, 60)
			}
			advanceTo(t, c, tc.hits[0]-15)
			if ch.beaconCount() != tc.start {
				t.Fatal("spent the first beacon too soon")
			}
			advanceTo(t, c, tc.hits[0]-14)
			if ch.beaconCount() != tc.start-1 {
				t.Fatal("first beacon must be spent 14f before damage")
			}
			for c.F < tc.end {
				if !c.Player.IsAnimationLocked(action.ActionSwap) {
					t.Fatalf("swap allowed at %d before tail recovery", c.F)
				}
				advanceTo(t, c, c.F+1)
			}
			if c.Player.IsAnimationLocked(action.ActionSwap) || ch.beaconCount() != 0 {
				t.Fatalf("still locked or unspent beacons at %d", c.F)
			}
			for name, want := range map[string][]int{"Variable Detection": {42}, "Gradation Detonation": {tc.direct}, "Gradation Beacon": tc.hits} {
				if !slices.Equal(hits[name], want) {
					t.Errorf("%s hit at %v, want %v", name, hits[name], want)
				}
			}
		})
	}
}

func TestTailDecisionAndSingleShotCancels(t *testing.T) {
	for _, gain := range []int{66, 68} {
		c, ch, hits := setupTiming(t, 0)
		ch.Skill(map[string]int{"hold": 1})
		ch.addBeacon()
		ch.addBeacon()
		ch.ChargeAttack(nil)
		c.Tasks.Add(ch.addBeacon, gain)
		advanceTo(t, c, 140)
		want := []int{69, 87, 114}
		if gain > 67 {
			want = []int{69, 96}
		}
		if !slices.Equal(hits["Gradation Beacon"], want) {
			t.Fatalf("gain at %d, shots %v, want %v", gain, hits["Gradation Beacon"], want)
		}
	}
	c, ch, hits := setupTiming(t, 0)
	ch.Skill(map[string]int{"hold": 1})
	ch.addBeacon()
	z, err := ch.ChargeAttack(nil)
	if err != nil {
		t.Fatal(err)
	}
	for next, want := range map[action.Action]int{action.ActionCharge: 84, action.ActionBurst: 96, action.ActionSwap: 100, action.ActionDash: 102, action.ActionJump: 111} {
		if got := z.Frames(next); got != want {
			t.Errorf("Z -> %v at %d, want %d", next, got, want)
		}
	}
	advanceTo(t, c, 84)
	z.OnRemoved(action.ChargeAttackState)
	advanceTo(t, c, 85)
	if !slices.Equal(hits["Gradation Beacon"], []int{85}) {
		t.Fatal("cancel erased launched shot")
	}
	q, _ := ch.Burst(nil)
	if q.Frames(action.ActionCharge) != 106 {
		t.Fatal("Q -> Z should take 106f")
	}
	advanceTo(t, c, 191)
	if ch.beaconCount() != 3 {
		t.Fatal("missing Q beacons on the Z transition")
	}
}

func TestLongChargeReleasesAfterFifteenShots(t *testing.T) {
	c, ch, hits := setupTiming(t, 6)
	ch.Skill(map[string]int{"hold": 1})
	ch.addBeacon()
	// Keep the supply above one until the player releases Z. This isolates
	// the 15+1 sample from the random number of C6 refunds.
	want := []int{68, 88, 106, 122, 142, 158, 180, 198, 216, 234, 252, 269, 288, 310, 327, 358}
	for _, f := range want[:15] {
		c.Tasks.Add(ch.addBeacon, f-13)
	}
	if err := c.Player.Exec(action.ActionCharge, keys.Mitya, map[string]int{"duration": 320}); err != nil {
		t.Fatal(err)
	}
	advanceTo(t, c, 372)
	if !c.Player.IsAnimationLocked(action.ActionSwap) {
		t.Fatal("long charge ended before the last shot recovered")
	}
	advanceTo(t, c, 373)
	if c.Player.IsAnimationLocked(action.ActionSwap) || !slices.Equal(hits["Gradation Beacon"], want) || !slices.Equal(hits["Gradation Detonation"], []int{32}) {
		t.Fatalf("15+1 charge at frame %d: %v", c.F, hits)
	}
}

func TestEarlyReleaseLeavesBeaconForBurst(t *testing.T) {
	c, ch, hits := setupTiming(t, 2)
	ch.Skill(map[string]int{"hold": 1})
	for ch.beaconCount() < 5 {
		ch.addBeacon()
	}
	c.Tasks.Add(ch.addBeacon, 60)
	if err := c.Player.Exec(action.ActionCharge, keys.Mitya, map[string]int{"duration": 120}); err != nil {
		t.Fatal(err)
	}
	advanceTo(t, c, 167)
	if !c.Player.IsAnimationLocked(action.ActionBurst) {
		t.Fatal("burst before final shot recovery")
	}
	advanceTo(t, c, 168)
	if got := hits["Gradation Beacon"]; !slices.Equal(got, []int{71, 88, 106, 124, 153}) ||
		ch.beaconCount() != 1 || !c.StarReactions.SuperconductActive || c.Player.IsAnimationLocked(action.ActionBurst) {
		t.Fatalf("early release at 120f: hits %v, beacons %d", got, ch.beaconCount())
	}
}

func TestBeaconPeriodSurvivesRefreshAndFullStack(t *testing.T) {
	c, ch, _ := setupTiming(t, 1)
	ch.Skill(map[string]int{"hold": 1})
	c.Events.Emit(event.OnStarSuperconduct)
	for _, step := range [][2]int{{83, 1}, {84, 2}, {171, 3}, {258, 4}, {345, 5}} {
		advanceTo(t, c, step[0])
		if ch.beaconCount() != step[1] {
			t.Fatalf("at %d have %d beacons, want %d", c.F, ch.beaconCount(), step[1])
		}
		c.Events.Emit(event.OnStarSuperconduct)
	}
	ch.spendBeacon()
	advanceTo(t, c, 449)
	if ch.beaconCount() != 4 {
		t.Fatal("full stack did not delay the next tick by 18f")
	}
	advanceTo(t, c, 450)
	if ch.beaconCount() != 5 {
		t.Fatal("full stack restarted the clock")
	}
}
