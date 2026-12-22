package yanfei

import (
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type char struct {
	*tmpl.Character
	maxTags           int
	sealStamReduction float64
	sealCount         int
	chargedBonus      bool
	burstBuff         []float64
	a1Buff            []float64
}

func NewChar(s *core.Core, w *character.CharWrapper, _ info.CharacterProfile) error {
	c := char{}
	c.Character = tmpl.NewWithWrapper(s, w)

	c.EnergyMax = 80
	c.BurstCon = 5
	c.SkillCon = 3
	c.NormalHitNum = normalHitNum

	c.maxTags = 3
	if c.Base.Cons >= 6 {
		c.maxTags = 4
	}

	c.sealStamReduction = 0.15
	if c.Base.Cons >= 1 {
		c.sealStamReduction = 0.25
	}

	w.Character = &c

	return nil
}

func (c *char) Init() error {
	c.a1Buff = make([]float64, attributes.EndStatType)
	c.burstBuff = make([]float64, attributes.EndStatType)
	c.burstBuff[attributes.DmgP] = burstBonus[c.TalentLvlBurst()]
	c.onExitField()
	if c.IsQixuan() {
		buff := attributes.Stats{attributes.PyroP: .30}
		c.AddStatMod(character.StatMod{Base: modifier.NewBase("yanfei-major", -1), AffectedStat: attributes.PyroP, Amount: func() []float64 {
			if c.MajorRite() {
				return buff[:]
			}
			return nil
		}})
	}
	if c.Base.Cons >= 2 {
		c.c2()
	}
	return nil
}

func (c *char) ActionStam(a action.Action, p map[string]int) float64 {
	if a == action.ActionCharge {
		if !c.StatusIsActive(sealBuffKey) {
			c.sealCount = 0
		}
		return 50 * (1 - c.sealStamReduction*float64(c.sealCount))
	}
	return c.Character.ActionStam(a, p)
}

// Hook that clears yanfei burst status and seals when she leaves the field
func (c *char) onExitField() {
	c.Core.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		if args[0].(int) != c.Index() {
			return
		}
		// Brilliance and seals end on exit. The next-Charged-Attack
		// bonus already earned at maximum seals has no exit condition.
		c.sealCount = 0
		c.DeleteStatus(sealBuffKey)
		c.DeleteStatus(burstBuffKey)
		c.DeleteAttackMod(burstDamageKey)
	}, "yanfei-exit")
}

func (c *char) gainSeal() {
	if !c.StatusIsActive(sealBuffKey) {
		c.sealCount = 0
	}
	if c.IsQixuan() && c.Base.Cons >= 6 && c.sealCount == 0 {
		c.sealCount++
	}
	c.setSeals(c.sealCount + 1)
}

func (c *char) setSeals(count int) {
	c.sealCount = min(c.maxTags, count)
	if c.MinorRite && c.sealCount == c.maxTags {
		c.chargedBonus = true
	}
}

func (c *char) Condition(fields []string) (any, error) {
	switch fields[0] {
	case "seal-count":
		if !c.StatusIsActive(sealBuffKey) {
			return 0, nil
		}
		return c.sealCount, nil
	default:
		return c.Character.Condition(fields)
	}
}

func (c *char) AnimationStartDelay(k info.AnimationDelayKey) int {
	if k == info.AnimationXingqiuN0StartDelay {
		return 4
	}
	return c.Character.AnimationStartDelay(k)
}
