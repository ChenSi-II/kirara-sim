package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"math"
	"math/rand/v2"
	"net/http"
	"os"
	"time"
)

type query struct {
	Operation string      `json:"operation"`
	Roster    []ownership `json:"roster,omitempty"`
	Preset    string      `json:"preset,omitempty"`
	Teams     [][]build   `json:"teams,omitempty"`
	Vote      *vote       `json:"vote,omitempty"`
	Receipt   string      `json:"receipt,omitempty"`
}

type measurement struct {
	Rotation *rotation  `json:"rotation,omitempty"`
	Mean     float64    `json:"mean"`
	Error    float64    `json:"error"`
	Delta    float64    `json:"delta"`
	Margin   float64    `json:"margin"`
	Samples  int        `json:"samples"`
	Damage   [4]float64 `json:"damage"`
	Energy   [4]energy  `json:"energy"`
}
type probe struct {
	Slot    int     `json:"slot"`
	Extra   float64 `json:"extra"`
	Success float64 `json:"success"`
}
type report struct {
	Results     []measurement `json:"results"`
	Observation *observation  `json:"observation,omitempty"`
	Stress      *[4]energy    `json:"stress,omitempty"`
	Probes      []probe       `json:"probes,omitempty"`
}

func measure(r, base *result, p preset) measurement {
	m := measurement{
		Mean:     r.Mean,
		Error:    r.SD / math.Sqrt(float64(r.N)),
		Samples:  r.N,
		Energy:   energyOf(r, p),
		Rotation: selectRotation(r.Cycles, p.Required),
	}
	for i, ch := range r.Members {
		m.Damage[i] = ch.Damage / (duration * float64(r.N))
	}
	if base != nil {
		m.Delta = r.Mean - base.Mean
		var ss float64
		for i, v := range r.Values {
			d := v - base.Values[i] - m.Delta
			ss += d * d
		}
		m.Margin = 1.96 * math.Sqrt(ss/float64((r.N-1)*r.N))
	}
	return m
}

func evaluate(ctx context.Context, p preset, q query) (report, error) {
	var out report
	analyze := q.Operation == "analyze"
	if (analyze && len(q.Teams) != 1) || (!analyze && (len(q.Teams) < 2 || len(q.Teams) > 4)) {
		return out, errBuild
	}
	seed := rand.Int64N(1 << 60)
	run := func(team []build, n int, stress bool, extra [4]float64) (*result, error) {
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		config, err := configFor(p, team, stress, extra)
		if err != nil {
			return nil, err
		}
		anchor := ""
		if !stress && extra == [4]float64{} {
			anchor = p.Anchor
		}
		return trial(request{
			Config: config, N: n, Seed: seed, Schedule: true,
			Cycles: anchor,
			Detail: !analyze, ctx: ctx,
		})
	}
	var base *result
	for _, team := range q.Teams {
		n := 48
		if analyze {
			n = 24
		}
		r, err := run(team, n, false, [4]float64{})
		if err != nil {
			return out, err
		}
		out.Results = append(out.Results, measure(r, base, p))
		if base == nil {
			base = r
		}
	}
	if !analyze {
		return out, nil
	}
	team := q.Teams[0]
	out.Observation = &observation{Hits: []hit{}, Timeline: []impact{}}
	if w := out.Results[0].Rotation; w != nil {
		config, err := configFor(p, team, false, [4]float64{})
		if err != nil {
			return out, err
		}
		if err := traceRotation(ctx, config, p.Anchor, seed, *w, out.Observation); err != nil {
			return out, err
		}
	}
	stress, err := run(team, 12, true, [4]float64{})
	if err != nil {
		return out, err
	}
	pressure := energyOf(stress, p)
	out.Stress = &pressure
	for i, planned := range p.Planned {
		if planned == 0 {
			continue
		}
		// Separate one-character feasibility checks. These theoretical ER values
		// are never scored as gear and never converted into DPS weights.
		step := .2
		if out.Results[0].Energy[i].Success >= .9 {
			step = -min(.2, team[i].Stats["er"])
			if step == 0 {
				continue
			}
		}
		for j := 1; j <= 2; j++ {
			var extra [4]float64
			extra[i] = step * float64(j)
			if extra[i] < -team[i].Stats["er"] {
				break
			}
			r, e := run(team, 8, false, extra)
			if e != nil {
				return out, e
			}
			rate := energyOf(r, p)[i].Success
			out.Probes = append(out.Probes, probe{i, extra[i], rate})
			if (rate >= .9) == (step > 0) {
				break
			}
		}
	}
	return out, nil
}

func dispatch(ctx context.Context, reader io.Reader, feedback *votes) (any, error) {
	var q query
	dec := json.NewDecoder(reader)
	dec.DisallowUnknownFields()
	if dec.Decode(&q) != nil || dec.Decode(new(any)) != io.EOF {
		return nil, errBuild
	}
	if q.Operation == "match" && q.Teams == nil && q.Vote == nil {
		return matchPresets(q.Roster)
	}
	if q.Roster != nil {
		return nil, errBuild
	}
	if feedback != nil && q.Teams == nil && (q.Operation == "share" || q.Operation == "withdraw") {
		return feedback.change(q)
	}
	if q.Operation != "analyze" && q.Operation != "compare" {
		return nil, errBuild
	}
	for _, p := range presets {
		if p.ID == q.Preset {
			return evaluate(ctx, p, q)
		}
	}
	return nil, errBuild
}

const limit = 128 << 10

func boardHandler() http.Handler {
	sem := make(chan struct{}, 2)
	feedback := newVotes()
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Type", "application/json")
		if r.Method != "POST" || r.URL.Path != "/v1/sim/board" || r.Header.Get("Content-Type") != "application/json" {
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		select {
		case sem <- struct{}{}:
			defer func() { <-sem }()
		default:
			w.WriteHeader(http.StatusServiceUnavailable)
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 110*time.Second)
		defer cancel()
		v, err := dispatch(ctx, http.MaxBytesReader(w, r.Body, limit), feedback)
		if err != nil {
			if errors.Is(err, context.DeadlineExceeded) {
				w.WriteHeader(http.StatusGatewayTimeout)
			} else {
				w.WriteHeader(http.StatusBadRequest)
			}
			return
		}
		_ = json.NewEncoder(w).Encode(v)
	})
}

func boardMain(mode string) bool {
	switch mode {
	case "--team":
		ctx, cancel := context.WithTimeout(context.Background(), 110*time.Second)
		defer cancel()
		v, err := dispatch(ctx, io.LimitReader(os.Stdin, limit+1), nil)
		if err != nil {
			v = map[string]bool{"rejected": true}
		}
		_ = json.NewEncoder(os.Stdout).Encode(v)
	case "--serve-teams":
		s := http.Server{Addr: "127.0.0.1:18764", Handler: boardHandler(), ReadTimeout: 10 * time.Second, WriteTimeout: 120 * time.Second, IdleTimeout: 30 * time.Second}
		if err := s.ListenAndServe(); err != nil {
			os.Exit(1)
		}
	default:
		return false
	}
	return true
}
