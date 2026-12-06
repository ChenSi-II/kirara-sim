package alyosha

import (
	"github.com/genshinsim/gcsim/internal/characters/alyosha/recorded"
	"github.com/genshinsim/gcsim/internal/characters/alyosha/timing"
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

type char struct {
	*tmpl.Character

	skillStacks int
	burstSrc    int
}

func NewChar(s *core.Core, w *character.CharWrapper, p info.CharacterProfile) error {
	if p.Params["community_frames"] != 0 {
		return recorded.NewChar(s, w, p)
	}
	c := char{}
	c.Character = tmpl.NewWithWrapper(s, w)

	c.EnergyMax = 70
	c.NormalHitNum = normalHitNum
	c.SkillCon = 3
	c.BurstCon = 5

	w.Character = &c

	return nil
}

func (c *char) Init() error {
	c.skillInit()
	c.a4Init()
	c.stellarInit()
	c.c1Init()
	c.c6Init()
	return nil
}

func (c *char) AnimationStartDelay(k info.AnimationDelayKey) int {
	if k == info.AnimationXingqiuN0StartDelay {
		return timing.XingqiuN0StartDelay
	}
	return c.Character.AnimationStartDelay(k)
}
