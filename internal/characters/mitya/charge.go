package mitya

import (
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
)

// The last shot has a longer windup than a continuous tick. The table
// contains 1, 4+1, 5+1 and 15+1 shots. For shorter strings we retain the
// sampled prefix and use the observed tail interval.
func (t chargeTiming) shot(i int, tail bool) int {
	last := len(t.hits) - 1
	if last == 0 {
		return t.hits[0]
	}
	if tail {
		if i == 0 {
			return single.hits[0]
		}
		return t.shot(i-1, false) + t.hits[last] - t.hits[last-1]
	}
	if i < last {
		return t.hits[i]
	}
	// Beyond the recorded string only the continuous cadence is known.
	// Never use a measured tail as a continuous shot.
	return t.hits[last-1] + (i-last+1)*18
}

func (c *char) ChargeAttack(p map[string]int) (action.Info, error) {
	count := c.beaconCount()
	if !c.reactorActive() || !c.overloaded || count == 0 {
		c.hit("Charged Attack", normalParams[c.TalentLvlAttack()][3], attacks.AttackTagExtra, attacks.ICDTagNone, chargeHit)
		return actionInfo(chargeFrames, action.ChargeAttackState), nil
	}
	timing := fourPlusOne
	switch {
	case count == 1:
		timing = single
	case c.Base.Cons >= 6:
		timing = longChannel
	case count == 5:
		timing = fivePlusOne
	}
	hold := c.reactorUntil - c.Core.F
	if d, ok := p["duration"]; ok {
		hold = min(hold, max(60, d))
	}
	c.channelSrc++
	src := c.channelSrc
	start := c.Core.F
	stop := func(action.AnimationState) {
		if src == c.channelSrc {
			c.channelSrc++
		}
	}
	active := func() bool {
		return src == c.channelSrc && c.Core.Player.Active() == c.Index() && c.reactorActive() && c.overloaded
	}
	c.Core.Tasks.Add(func() {
		if active() {
			c.hit("Gradation Detonation", normalParams[c.TalentLvlAttack()][8], attacks.AttackTagExtra, attacks.ICDTagExtraAttack, 0)
		}
	}, timing.direct)

	// On release, the final laser must finish before swapping out. Check
	// again 0.2s after each spend so a newly created beacon can extend Z.
	end := timing.shot(count-1, true) + tailRecovery
	var launch func(int, bool)
	launch = func(i int, tail bool) {
		hit := timing.shot(i, tail)
		if tail {
			end = hit + tailRecovery
		}
		c.Core.Tasks.Add(func() {
			if !active() || !c.spendBeacon() {
				end = c.Core.F - start
				return
			}
			// Once launched, the hit survives a legal cancel.
			c.starHit("Gradation Beacon", normalParams[c.TalentLvlAttack()][9], beaconTravel, beaconTravel, false)
			if tail {
				return
			}
			c.Core.Tasks.Add(func() {
				left := c.beaconCount()
				if !active() || left == 0 {
					end = hit + tailRecovery
					return
				}
				last := left == 1 || timing.shot(i+1, false)-beaconTravel >= hold
				if !last {
					end = timing.shot(i+left, true) + tailRecovery
				}
				launch(i+1, last)
			}, tailDecision)
		}, start+hit-beaconTravel-c.Core.F)
	}
	launch(0, count == 1)
	// A live generator or C6 refund can extend a channel beyond the initial
	// estimate. As with other channels, Frames(next) controls the real lock.
	length := hold + 60
	if count == 1 {
		length = 111
	} else if c.Base.Cons < 6 {
		// With no C6 refunds the fastest source during Z is one new
		// beacon every 87f. Bound the animation by the most that can fit,
		// even if a generation tick coincides with the first spend.
		length = min(length, timing.shot(count+2, true)+tailRecovery)
	}
	return action.Info{
		AnimationLength: length, CanQueueAfter: 84, State: action.ChargeAttackState, OnRemoved: stop,
		Frames: func(next action.Action) int {
			if count == 1 {
				switch next {
				case action.ActionCharge:
					return 84
				case action.ActionBurst:
					return 96
				case action.ActionDash:
					return 102
				case action.ActionJump:
					return 111
				}
			}
			return end
		},
	}, nil
}
