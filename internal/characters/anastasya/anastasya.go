package anastasya

import (
	"fmt"
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/reactable"
)

// All animation/hitmarks, seal shortening and release-window defaults are
// explicitly unmeasured assumptions, not Nanoka numeric talent data. See README.
type char struct {
	chainUntil    int
	polestarBonus float64

	*tmpl.Character
	glory                                                bool
	blessingRemaining, crownRemaining                    int
	burstUntil                                           int
	burstGlory, paused                                   bool
	crownNext, honorUntil                                int
	sealedUntil, releaseUntil, shareUntil                [info.MaxChars]int
	releaseStage                                         int
	sealReduction, sealICD, releaseWindow, nextReduction int
	c2MercyUntil, c2GloryUntil                           int
	c6Until, c6Ready                                     int
	c6Mercy, c6Glory, c6OwnAllHonors                     bool
}

func init() { core.RegisterCharFunc(keys.Anastasya, NewChar) }
func NewChar(s *core.Core, w *character.CharWrapper, p info.CharacterProfile) error {
	c := &char{Character: tmpl.NewWithWrapper(s, w), sealReduction: 60, sealICD: 6, releaseWindow: 600}
	if v, ok := p.Params["seal_reduction"]; ok {
		c.sealReduction = max(0, v)
	}
	if v, ok := p.Params["seal_icd"]; ok {
		c.sealICD = max(0, v)
	}
	if v, ok := p.Params["release_window"]; ok {
		c.releaseWindow = max(1, v)
	}
	c.EnergyMax = 50
	c.NormalHitNum = 5
	c.SkillCon = 5
	c.BurstCon = 3
	c.polestarBonus = float64(p.Params["polestar_bonus"]) / 100
	w.Character = c
	return nil
}
func (c *char) Init() error {
	c.InitStellarRadiance()
	c.Core.StarReactions.Enabled = true
	c.Core.Flags.Custom[reactable.StellarConductEnableKey] = 1
	c.Core.Flags.Custom[reactable.StellarSwirlEnableKey] = 1
	c.initEffects()
	c.Core.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		from, to := args[0].(int), args[1].(int)
		if from == c.Index() && !c.burstGlory && c.Core.F < c.burstUntil && c.sealedUntil[c.Index()] <= c.Core.F && c.releaseUntil[c.Index()] <= c.Core.F {
			// Hyperlink 11490002: Sealing starts at the full corresponding Burst duration.
			c.seal(c.Index(), int(burstParams[c.TalentLvlBurst()][15]*60))
		}
		if to == c.Index() && c.releaseUntil[c.Index()] > c.Core.F {
			c.releaseUntil[c.Index()] = 0
			c.triumph(1)
			c.resume()
		}
		if from == c.Index() && c.Base.Cons >= 6 && c.c6Mercy && c.Core.F < c.c6Until {
			c.c6Mercy = false
			c.triumph(2)
		}
	}, "anastasya-swap")
	c.QueueCharTask(c.tick, 1)
	return nil
}
func (c *char) tick() {
	now := c.Core.F
	for i := range c.Core.Player.Chars() {
		if c.sealedUntil[i] > 0 && now >= c.sealedUntil[i] {
			c.unseal(i)
		}
	}
	// A late Mercy swap can leave Sealing active after the Burst's crown pause expires.
	if c.paused && !c.burstGlory && now >= c.burstUntil {
		c.resume()
	}
	if !c.paused {
		if c.blessingRemaining > 0 {
			c.blessingRemaining--
			if c.blessingRemaining == 0 {
				c.glory = false
			}
		}
		if c.crownRemaining > 0 {
			c.crownRemaining--
		}
	}
	if c.crownRemaining > 0 && now >= c.crownNext {
		c.crownNext = now + 120
		c.crownAttack()
	}
	if c.paused && now >= c.burstUntil {
		pending := c.releaseStage > 0 && now < c.chainUntil
		if c.releaseStage > 0 && now >= c.chainUntil {
			c.resume()
		}
		for i := range c.Core.Player.Chars() {
			if c.sealedUntil[i] > now || c.releaseUntil[i] > now {
				pending = true
			}
		}
		if !pending {
			c.resume()
		}
	}
	c.QueueCharTask(c.tick, 1)
}
func (c *char) seal(i, duration int) {
	c.sealedUntil[i] = c.Core.F + duration
	c.releaseUntil[i] = 0
	c.shareUntil[i] = c.sealedUntil[i] + 480
}
func (c *char) unseal(i int) {
	c.sealedUntil[i] = 0
	c.releaseUntil[i] = c.Core.F + c.releaseWindow
	c.shareUntil[i] = c.Core.F + 480
	if i != c.Index() {
		c.c6Glory = false
	}
}
func (c *char) shortenSeals() {
	if c.Core.F < c.nextReduction || c.sealReduction == 0 {
		return
	}
	c.nextReduction = c.Core.F + c.sealICD
	for i := range c.Core.Player.Chars() {
		if c.sealedUntil[i] <= c.Core.F {
			continue
		}
		c.sealedUntil[i] -= c.sealReduction
		if c.sealedUntil[i] <= c.Core.F {
			c.unseal(i)
		} else {
			c.shareUntil[i] = c.sealedUntil[i] + 480
		}
	}
}
func (c *char) resume() { c.paused = false; c.burstUntil = 0; c.releaseStage = 0 }
func (c *char) CheckSwap(to keys.Char) error {
	ch, ok := c.Core.Player.ByKey(to)
	if ok && c.sealedUntil[ch.Index()] > c.Core.F {
		return player.ErrActionNotReady
	}
	return nil
}
func (c *char) OverridesSwap(to keys.Char) bool {
	if c.Core.Player.Active() != c.Index() || !c.burstGlory {
		return false
	}
	ch, ok := c.Core.Player.ByKey(to)
	return ok && ch.Index() != c.Index() && c.releaseUntil[ch.Index()] > c.Core.F
}
func (c *char) ExecuteSwapOverride(to keys.Char) (action.Info, error) {
	if !c.OverridesSwap(to) {
		return action.Info{}, fmt.Errorf("no release available for %s", to)
	}
	ch, _ := c.Core.Player.ByKey(to)
	c.releaseUntil[ch.Index()] = 0
	return c.annihilation(1, false), nil
}
func (c *char) releaseAvailable() bool {
	if !c.burstGlory {
		return false
	}
	if c.releaseStage > 0 && c.Core.F < c.chainUntil {
		return true
	}
	for i := range c.Core.Player.Chars() {
		if i != c.Index() && c.releaseUntil[i] > c.Core.F {
			return true
		}
	}
	return false
}
func (c *char) ActionReady(a action.Action, p map[string]int) (bool, action.Failure) {
	if a == action.ActionSkill && p["hold"] == 0 && (c.releaseAvailable() || (c.c6Glory && c.Core.F < c.c6Until)) {
		return true, action.NoFailure
	}
	if (a == action.ActionCharge || a == action.ActionAim) && c.glory {
		return false, action.SkillCD
	}
	return c.Character.ActionReady(a, p)
}
func (c *char) Condition(fields []string) (any, error) {
	switch fields[0] {
	case "glory":
		return c.glory, nil
	case "sealed":
		return c.sealedUntil[c.Index()] > c.Core.F, nil
	case "release-stage":
		return c.releaseStage, nil
	case "paused":
		return c.paused, nil
	}
	return c.Character.Condition(fields)
}
