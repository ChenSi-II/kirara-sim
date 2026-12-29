package character

import (
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type Polarity uint8

const (
	Xianyang Polarity = 1 << iota
	Dongyin
)

func polarity(p info.CharacterProfile) Polarity {
	if v, ok := p.Params["qixuan"]; ok && v == 0 {
		return 0
	}
	switch p.Base.Key {
	case keys.Xiao, keys.Yanfei, keys.HuTao, keys.Keqing, keys.Ganyu, keys.Chongyun:
		return Xianyang
	case keys.Xianyun, keys.Yelan, keys.Qingping, keys.Shenhe:
		return Dongyin
	case keys.Pingmo, keys.Zhongli:
		return Xianyang | Dongyin
	}
	return 0
}

func (c *CharWrapper) IsQixuan() bool { return c.Qixuan != 0 }

func (c *CharWrapper) MajorRite() bool { return c.IsQixuan() && c.StatusDuration("qixuan-major") > 0 }

func (c *CharWrapper) IsLiyue() bool {
	return c.CharZone == info.ZoneLiyue || c.CharZone == info.ZoneNodKraiZibai
}

// AddStatBonus refreshes a named, non-stacking stat bonus.
func (c *CharWrapper) AddStatBonus(key string, stat attributes.Stat, value float64, frames int) {
	var buff attributes.Stats
	buff[stat] = value
	c.AddStatMod(StatMod{Base: modifier.NewBase(key, frames), AffectedStat: stat, Amount: func() []float64 { return buff[:] }})
}

func (c *CharWrapper) AddElementalBonus(key string, value float64, frames int) {
	var buff attributes.Stats
	for stat := attributes.PyroP; stat <= attributes.DendroP; stat++ {
		buff[stat] = value
	}
	c.AddStatMod(StatMod{Base: modifier.NewBase(key, frames), AffectedStat: attributes.NoStat, Amount: func() []float64 { return buff[:] }})
}
