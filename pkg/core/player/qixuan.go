package player

import (
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

// Minor Rite checks the party's two polarities. Major Rite additionally
// requires casts by distinct characters, even with a dual-polarity caster.
func (h *Handler) initQixuan() {
	var party character.Polarity
	for _, ch := range h.chars {
		party |= ch.Qixuan
	}
	if party != character.Xianyang|character.Dongyin {
		return
	}
	last := make([]int, len(h.chars))
	for i, ch := range h.chars {
		ch.MinorRite = ch.IsQixuan()
		last[i] = -1 << 30
	}
	ready := -1 << 30
	cast := func(trigger event.Event) {
		now := *h.F
		active := h.ActiveChar()
		if !active.IsQixuan() {
			return
		}
		last[h.active] = now
		if now < ready {
			return
		}
		for i, other := range h.chars {
			if i == h.active || now-last[i] > 8*60 || !other.IsQixuan() || active.Qixuan|other.Qixuan != party {
				continue
			}
			ready = now + 18*60
			for _, ch := range h.chars {
				if ch.IsQixuan() {
					ch.AddStatus("qixuan-major", 30*60, false)
				}
			}
			h.Events.Emit(event.OnMajorRite, trigger)
			return
		}
	}
	for _, trigger := range []event.Event{event.OnSkill, event.OnBurst} {
		h.Events.Subscribe(trigger, func(...any) { cast(trigger) }, "qixuan")
	}
}
