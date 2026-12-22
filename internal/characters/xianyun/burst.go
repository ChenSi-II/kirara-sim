package xianyun

import (
	"slices"
	"strings"

	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

var burstFrames []int

const (
	burstHeal    = 4 // First heal is about 4f after hitmark
	burstHitmark = 75
	burstKey     = "xianyun-burst"
	// 16 seconds duration
	burstDuration  = 16 * 60
	burstRadius    = 7
	burstDoTRadius = 4.8
	burstDoTDelay  = 5
	// TODO: fragile
	// used to make sure that only 1 plunge dmg instance consumes an adeptal assistance stack
	// purely needed because of kazuha a1 right now
	lossKey = "xianyun-burst-loss-icd"
	lossIcd = 3
)

// TODO: dummy frame data from shenhe
func init() {
	burstFrames = frames.InitAbilSlice(103) // Q -> J
	burstFrames[action.ActionAttack] = 101  // Q -> N1
	burstFrames[action.ActionCharge] = 102  // Q -> CA
	burstFrames[action.ActionSkill] = 101   // Q -> E
	burstFrames[action.ActionDash] = 101    // Q -> D
	burstFrames[action.ActionWalk] = 101    // Q -> Walk
	burstFrames[action.ActionSwap] = 99     // Q -> Swap
}

func (c *char) Burst(p map[string]int) (action.Info, error) {
	c.SetCD(action.ActionBurst, 18*60)
	c.ConsumeEnergy(18)
	c.burstCast()
	return action.Info{
		Frames:          frames.NewAbilFunc(burstFrames),
		AnimationLength: burstFrames[action.InvalidAction],
		CanQueueAfter:   burstFrames[action.ActionSwap], // earliest cancel
		State:           action.BurstState,
	}, nil
}

func (c *char) burstCast() {
	// initial heal
	c.QueueCharTask(func() {
		ai := info.AttackInfo{
			ActorIndex: c.Index(),
			Abil:       "Stars Gather at Dusk (Initial)",
			AttackTag:  attacks.AttackTagElementalBurst,
			ICDTag:     attacks.ICDTagNone,
			ICDGroup:   attacks.ICDGroupDefault,
			StrikeType: attacks.StrikeTypeDefault,
			Element:    attributes.Anemo,
			Durability: 25,
			Mult:       burst[c.TalentLvlBurst()],
		}

		burstArea := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 7)
		c.Core.QueueAttack(ai, burstArea, 0, 0)

		c.Core.Player.Heal(info.HealInfo{
			Caller:  c.Index(),
			Target:  -1,
			Message: "Stars Gather at Dusk Heal (Initial)",
			Src:     healInstantP[c.TalentLvlBurst()]*c.TotalAtk() + healInstantFlat[c.TalentLvlBurst()],
			Bonus:   c.Stat(attributes.Heal),
		})

		duration := burstDuration
		if c.MinorRite {
			duration += 240
		}
		c.restored = 0
		c.AddStatus(burstKey, duration, false)

		c.c6()

		for _, char := range c.Core.Player.Chars() {
			// Due to the mechanism for how other characters check if they can do higher jumps
			// The other characters need to have the buff status on themselves.
			char.AddStatus(player.XianyunAirborneBuff, duration, false)
		}

		c.adeptalAssistStacks = 8

		// TODO: From the frames sheet the heal timings are kind of all over the place
		expiry := c.StatusExpiry(burstKey)
		for i := burstHeal; i < duration; i += 2.5 * 60 {
			// Recasting the extended Burst replaces the previous Starwicker.
			c.Core.Tasks.Add(func() {
				if c.StatusExpiry(burstKey) == expiry {
					c.burstHealDoT()
				}
			}, i)
		}
		c.Core.Tasks.Add(func() {
			if c.StatusExpiry(burstKey) == expiry {
				c.adeptalAssistStacks = 0
			}
		}, duration)

		c.a4StartUpdate()
	}, burstHitmark)
}

func (c *char) burstPlungeDoTTrigger() {
	c.Core.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
		// ApplyAttack occurs only once per attack, so we do not need to add an ICD status
		atk := args[0].(*info.AttackEvent)

		// TODO: fragile
		// needs to be like this because of raiden q plunge being burst dmg not plunge dmg
		if atk.Info.AttackTag != attacks.AttackTagPlunge &&
			!strings.Contains(atk.Info.Abil, "Low Plunge") &&
			!strings.Contains(atk.Info.Abil, "High Plunge") {
			return
		}

		c.a4Eligible = false
		if atk.Info.Durability == 0 {
			// plunge collisions have 0 durability
			return
		}

		active := c.Core.Player.ActiveChar()
		if active.Index() != atk.Info.ActorIndex {
			return
		}
		if active.StatusDuration(player.XianyunAirborneBuff) == 0 {
			return
		}

		if c.adeptalAssistStacks <= 0 {
			return
		}

		// A follow-up shares its landing's 0.4s window. It only costs a
		// second stack if A4 actually buffs a second damage instance.
		if slices.Contains(atk.Info.AdditionalTags, attacks.AttackTagPlungeFollowup) {
			i := active.Index()
			c.a4Eligible = c.IsQixuan() && c.Core.F < c.a4Ready[i] && c.a4Count[i] == 1
			return
		}
		if c.StatusIsActive(lossKey) {
			return
		}
		c.AddStatus(lossKey, lossIcd, false)

		c.a4Eligible = true
		c.starwicker()
	}, "xianyun-starwicker-plunge-hook")
}

func (c *char) burstHealDoT() {
	c.Core.Player.Heal(info.HealInfo{
		Caller:  c.Index(),
		Target:  -1,
		Message: "Starwicker Heal",
		Src:     healDotP[c.TalentLvlBurst()]*c.TotalAtk() + healDotFlat[c.TalentLvlBurst()],
		Bonus:   c.Stat(attributes.Heal),
	})
}

func (c *char) starwicker() {
	if c.adeptalAssistStacks <= 0 {
		return
	}
	aoe := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, burstDoTRadius)
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Starwicker",
		AttackTag:  attacks.AttackTagElementalBurst,
		ICDTag:     attacks.ICDTagElementalBurst,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeDefault,
		Element:    attributes.Anemo,
		Durability: 25,
		Mult:       burstDot[c.TalentLvlBurst()],
	}
	c.Core.QueueAttack(
		ai,
		aoe,
		burstDoTDelay,
		burstDoTDelay, c.starwickerHit,
	)
	c.adeptalAssistStacks--
	c.Core.Log.NewEvent("Xianyun Adeptal Assistance stack consumed", glog.LogPreDamageMod, c.Core.Player.Active()).
		Write("effect_ends_at", c.StatusExpiry(player.XianyunAirborneBuff)).
		Write("stacks_left", c.adeptalAssistStacks)
	if c.adeptalAssistStacks == 0 {
		for _, char := range c.Core.Player.Chars() {
			char.DeleteStatus(player.XianyunAirborneBuff)
		}
	}
}

func (c *char) starwickerHit(hit info.AttackCB) {
	e, ok := hit.Target.(info.Enemy)
	if !ok || !c.MajorRite() {
		return
	}
	ele := c.Core.Player.ActiveChar().Base.Element
	e.AddResistMod(info.ResistMod{Base: modifier.NewBase("xianyun-major-"+ele.String(), 270), Ele: ele, Value: -.40})
}
