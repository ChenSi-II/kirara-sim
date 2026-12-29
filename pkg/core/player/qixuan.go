package player

import (
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

// A dual-polarity character supplies both traits but counts as one member.
func (h *Handler) initQixuan() {
	var party character.Polarity
	members := 0
	for _, ch := range h.chars {
		if ch.IsQixuan() {
			members++
			party |= ch.Qixuan
		}
	}
	if members < 2 || party != character.Xianyang|character.Dongyin {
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
