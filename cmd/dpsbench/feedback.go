package main

import (
	"crypto/rand"
	"encoding/hex"
	"sync"
	"time"
)

// Only an explicit report of a team in use is counted. No roster, configuration,
// account identifier or transport metadata is copied into the rolling sample.
type vote struct {
	Rank int `json:"rank"`
	Band int `json:"band"`
}
type contribution struct {
	Preset string
	vote
}
type votes struct {
	sync.Mutex
	items map[string]contribution
}

func newVotes() *votes { return &votes{items: map[string]contribution{}} }

func (v *votes) erase(id string) bool {
	v.Lock()
	defer v.Unlock()
	if _, exists := v.items[id]; !exists {
		return false
	}
	delete(v.items, id)
	return true
}

func (v *votes) change(q query) (any, error) {
	if q.Operation == "withdraw" && len(q.Receipt) == 32 {
		v.erase(q.Receipt)
		return map[string]bool{"removed": true}, nil
	}
	if q.Operation != "share" || q.Vote == nil || q.Vote.Rank < 1 || q.Vote.Rank > len(presets) || q.Vote.Band < 0 || q.Vote.Band > 30 {
		return nil, errBuild
	}
	known := false
	for _, p := range presets {
		if p.ID == q.Preset {
			known = true
		}
	}
	if !known {
		return nil, errBuild
	}
	var raw [16]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return nil, err
	}
	id := hex.EncodeToString(raw[:])
	v.Lock()
	defer v.Unlock()
	if len(v.items) >= 10000 {
		return nil, errBuild
	}
	v.items[id] = contribution{q.Preset, *q.Vote}
	time.AfterFunc(24*time.Hour, func() { v.erase(id) })
	total, below, top := 0, 0, 0
	for _, c := range v.items {
		if c.Preset != q.Preset {
			continue
		}
		total++
		if c.Band < q.Vote.Band {
			below++
		}
		if c.Rank <= 3 {
			top++
		}
	}
	resp := map[string]any{"receipt": id}
	if total >= 30 {
		resp["reports"] = total
		resp["below"] = below
		resp["top"] = top
	}
	return resp, nil
}
