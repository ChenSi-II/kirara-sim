package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"sync"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/stats"
)

// This optional CLI collector observes the very same iterations as the DPS
// statistics. It does not change the simulation result or the viewer schema.
type reactionTrace struct {
	mu         sync.Mutex
	file       *os.File
	out        *bufio.Writer
	iterations int
	err        error
	closed     bool
}

func openReactionTrace(path string) (*reactionTrace, error) {
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o600)
	if err != nil {
		return nil, err
	}
	t := &reactionTrace{file: f, out: bufio.NewWriter(f)}
	stats.Register(stats.Config{Name: "reaction-trace", New: t.newCollector})
	return t, nil
}

func (t *reactionTrace) finish(want int) error {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.closed = true // ignore any subsequent debug sample
	if t.err != nil {
		return t.err
	}
	if t.iterations != want {
		return fmt.Errorf("reaction trace has %d of %d iterations, check collect_stats", t.iterations, want)
	}
	return t.out.Flush()
}

type tracedHit struct {
	Frame   int               `json:"frame"`
	Target  info.TargetKey    `json:"target"`
	Actor   string            `json:"actor"`
	Source  string            `json:"source"`
	Element string            `json:"element"`
	Applied bool              `json:"applied,omitempty"`
	Before  []string          `json:"before,omitempty"`
	OnField bool              `json:"onField,omitempty"`
	Swirls  []string          `json:"swirls,omitempty"`
	Amp     info.ReactionType `json:"amp,omitempty"`
	Damage  float64           `json:"damage,omitempty"`
}

type traceIteration struct {
	trace *reactionTrace
	Seed  uint64      `json:"seed,string"`
	Hits  []tracedHit `json:"hits"`
}

func (t *reactionTrace) newCollector(c *core.Core) (stats.Collector, error) {
	run := &traceIteration{trace: t, Seed: uint64(c.Seed), Hits: make([]tracedHit, 0)}
	// Combat makes a distinct AttackEvent copy for every target. Several attacks
	// with the same frame, source and target can resolve before damage callbacks.
	pending := make(map[*info.AttackEvent]int)
	hit := func(e *enemy.Enemy, a *info.AttackEvent) tracedHit {
		return tracedHit{Frame: c.F, Target: e.Key(), Actor: c.Player.ByIndex(a.Info.ActorIndex).Base.Key.String(),
			Source: a.Info.Abil, Element: a.Info.Element.String(), OnField: c.Player.Active() == a.Info.ActorIndex}
	}
	const key = "cli-reaction-trace"
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		e, ok := args[0].(*enemy.Enemy)
		a := args[1].(*info.AttackEvent)
		if !ok || a.Info.SourceIsSim {
			return
		}
		// After the ICD check, before reactions consume any aura.
		h := hit(e, a)
		h.Applied = true
		for mod := range info.ReactionModKeyEnd {
			if e.GetAuraDurability(mod) > info.ZeroDur {
				h.Before = append(h.Before, mod.String())
			}
		}
		pending[a] = len(run.Hits)
		run.Hits = append(run.Hits, h)
	}, key)
	for evt, ele := range map[event.Event]string{
		event.OnSwirlPyro: "pyro", event.OnSwirlCryo: "cryo", event.OnSwirlElectro: "electro",
		event.OnSwirlHydro: "hydro", event.OnStellarSwirl: "cryo",
	} {
		c.Events.Subscribe(evt, func(args ...any) {
			if i, ok := pending[args[1].(*info.AttackEvent)]; ok {
				run.Hits[i].Swirls = append(run.Hits[i].Swirls, ele)
			}
		}, key)
	}
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		e, ok := args[0].(*enemy.Enemy)
		a := args[1].(*info.AttackEvent)
		if !ok || a.Info.SourceIsSim {
			return
		}
		damage := args[2].(float64)
		if i, applied := pending[a]; applied {
			delete(pending, a)
			run.Hits[i].Damage = damage
			if a.Info.Amped {
				run.Hits[i].Amp = a.Info.AmpType
			}
		} else if damage > 0 {
			h := hit(e, a)
			h.Damage = damage
			run.Hits = append(run.Hits, h)
		}
	}, key)
	return run, nil
}

func (r *traceIteration) Flush(_ *core.Core, _ *stats.Result) {
	t := r.trace
	data, err := json.Marshal(r)
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.err != nil || t.closed {
		return
	}
	if err != nil {
		t.err = err
		return
	}
	_, t.err = t.out.Write(append(data, '\n'))
	t.iterations++
}
