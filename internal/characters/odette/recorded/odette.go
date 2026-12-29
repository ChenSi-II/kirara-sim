package recorded

import (
	"github.com/genshinsim/gcsim/internal/characters/odette/timing"
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

type char struct {
	*tmpl.Character
	codaCooldownUntil int
	doubleSrc         int
	doubleTimeline    int
	doubleFromBurst   bool
	splendor          [info.MaxChars]int
}

// Queries and execution must see the same button. A reset can affect
// the base skill only. It can never clear the independent Coda cooldown.
func (c *char) Cooldown(a action.Action) int {
	if a == action.ActionSkill && c.StatusIsActive(codaKey) && c.StatusIsActive(doubleKey) {
		return max(0, c.codaCooldownUntil-c.Core.F)
	}
	return c.Character.Cooldown(a)
}

func (c *char) Charges(a action.Action) int {
	if a == action.ActionSkill && c.StatusIsActive(codaKey) && c.StatusIsActive(doubleKey) {
		if c.Cooldown(a) == 0 {
			return 1
		}
		return 0
	}
	return c.Character.Charges(a)
}

func (c *char) ActionReady(a action.Action, p map[string]int) (bool, action.Failure) {
	if a == action.ActionSkill && c.StatusIsActive(codaKey) && c.StatusIsActive(doubleKey) {
		if c.Core.F < c.codaCooldownUntil {
			return false, action.SkillCD
		}
		return true, action.NoFailure
	}
	return c.Character.ActionReady(a, p)
}

func NewChar(s *core.Core, w *character.CharWrapper, _ info.CharacterProfile) error {
	c := &char{Character: tmpl.NewWithWrapper(s, w)}
	c.EnergyMax = 60
	c.NormalHitNum = 5
	c.SkillCon = 3
	c.BurstCon = 5
	w.Character = c
	return nil
}

func (c *char) AnimationStartDelay(k info.AnimationDelayKey) int {
	if k == info.AnimationXingqiuN0StartDelay {
		return timing.XingqiuN0StartDelay
	}
	return c.Character.AnimationStartDelay(k)
}

func (c *char) Init() error {
	c.InitStellarRadiance()
	c.initAscensions()
	c.initConstellations()
	return nil
}
