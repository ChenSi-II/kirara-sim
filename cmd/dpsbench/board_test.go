package main

import (
	"bytes"
	"context"
	"encoding/json"
	"math"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"testing"
)

func synthetic(p preset) []build {
	weapons := map[string]string{
		"RaidenShogun": "thecatch", "Xingqiu": "sacrificialsword", "Bennett": "favoniussword", "Xiangling": "favoniuslance",
		"Yelan": "favoniuswarbow", "Zhongli": "favoniuslance", "HuTao": "staffofhoma", "Nahida": "sacrificialfragments",
		"KukiShinobu": "ironsting", "Furina": "favoniussword", "Neuvillette": "prototypeamber", "Baizhu": "prototypeamber",
		"KaedeharaKazuha": "ironsting", "KamisatoAyaka": "amenomakageuchi", "SangonomiyaKokomi": "prototypeamber", "Shenhe": "favoniuslance",
	}
	var out []build
	for slot, key := range p.Keys {
		if p.Reference != nil {
			weapons[key] = p.Reference.Weapons[slot]
		}
		out = append(out, build{Key: key, Level: 90, Cap: 90, Cons: 0, Talents: []int{8, 9, 9}, Weapon: weapons[key], WeaponLevel: 90, WeaponCap: 90, Refine: 1, Stats: map[string]float64{"atk": 311, "atk%": .45, "er": 1.8, "cr": .45, "cd": .8}})
	}
	return out
}

func TestStaticCatalog(t *testing.T) {
	ids := make(map[string]bool)
	teams := make(map[[4]string]bool)
	roster := make(map[string]ownership)
	for _, p := range presets {
		if p.Anchor != "skill" && p.Anchor != "burst" || p.Required[0].Skill == 0 {
			t.Fatal("missing rotation targets")
		}
		keys := p.Keys
		slices.Sort(keys[:])
		if ids[p.ID] || teams[keys] || len(p.ID) == 0 || len(p.ID) > 64 || len(p.Rotation) >= 12000 {
			t.Fatal("invalid or duplicate preset")
		}
		ids[p.ID], teams[keys] = true, true
		for i, k := range keys {
			if k == "" || i > 0 && keys[i-1] == k || p.Planned[i] < 0 {
				t.Fatal("invalid member or burst target")
			}
			roster[k] = ownership{Key: k}
		}
		if ref := p.Reference; ref != nil {
			if ref.DPS <= 0 || ref.NoDrops <= 0 || ref.CycleFrames <= 0 || ref.CycleDamage <= 0 || !strings.HasPrefix(p.ID, "sim-") {
				t.Fatal("invalid reference")
			}
			team := synthetic(p)
			for i := range team {
				team[i].Sets = map[string]int{ref.Sets[i]: 4}
				team[i].Cons = ref.Cons[i]
			}
			if _, err := configFor(p, team, false, [4]float64{}); err != nil {
				t.Fatal("invalid reference equipment")
			}
		}
	}
	var box []ownership
	for _, hint := range roster {
		box = append(box, hint)
	}
	matches, err := matchPresets(box)
	if err != nil || len(matches) != len(presets) || len(loadPresets(catalog)) == 0 {
		t.Fatal("incomplete static catalog")
	}
	// An extra member must never generate additional rosters.
	matches, err = matchPresets(append(box, ownership{Key: "Unknown"}))
	if err != nil || len(matches) != len(presets) {
		t.Fatal("unexpected team generation")
	}
	for _, request := range []string{
		`{"operation":"generate","roster":[]}`,
		`{"operation":"iterate","preset":"rational-1"}`,
		`{"operation":"analyze","roster":[]}`,
		`{"operation":"match","roster":[],"rotation":"skill"}`,
	} {
		if _, err := dispatch(context.Background(), strings.NewReader(request), nil); err == nil {
			t.Fatal("accepted unsupported catalog request")
		}
	}
}

func TestBoardPresets(t *testing.T) {
	for _, p := range presets {
		t.Run(p.ID, func(t *testing.T) {
			config, err := configFor(p, synthetic(p), false, [4]float64{})
			if err != nil {
				t.Fatal(err)
			}
			q := request{Config: config, N: 2, Seed: 5341, Schedule: true, Detail: true}
			r, e := trial(q)
			if e != nil {
				t.Fatal(e)
			}
			q.board = &observation{}
			q.Cycles = p.Anchor
			traced, e := trial(q)
			if e != nil {
				t.Fatal(e)
			}
			if r.Mean != traced.Mean || r.SD != traced.SD || energyOf(r, p) != energyOf(traced, p) {
				t.Fatal("observer changed combat")
			}
			checkCycles(t, traced, p)
			o := q.board
			if len(o.Timeline) == 0 || o.Truncated {
				t.Fatal("missing trace")
			}
			for i, m := range r.Members {
				if m.Skills+m.Bursts == 0 {
					t.Fatalf("missing actions for slot %d", i)
				}
			}
			if p.ID == "rational-1" {
				snap := map[int]int{}
				buffs := 0
				for _, event := range o.Timeline {
					h := o.Hits[event.Group]
					if h.Source == "Pyronado" {
						snap[event.Snapshot]++
						for _, mod := range h.Modifiers {
							if strings.Contains(mod.Source, "bennett") && mod.Stat == "atk" && mod.Value > 0 {
								buffs++
							}
						}
					}
				}
				repeated := false
				for _, n := range snap {
					if n > 1 {
						repeated = true
					}
				}
				if !repeated || buffs == 0 {
					t.Fatal("missing snapshot or Bennett bonus")
				}
			}
		})
	}
}

func TestObservationSize(t *testing.T) {
	p := presets[0]
	config, err := configFor(p, synthetic(p), false, [4]float64{})
	if err != nil {
		t.Fatal(err)
	}
	// Many distinct modifier snapshots can still fit in one response.
	o := &observation{Hits: make([]hit, 2800), hitBytes: 3 << 20}
	if _, err := trial(request{Config: config, N: 1, Seed: 101, board: o}); err != nil || o.Truncated || len(o.Hits) <= 2800 {
		t.Fatal("small groups unnecessarily truncated")
	}
	o = &observation{hitBytes: 14 << 20}
	if _, err := trial(request{Config: config, N: 1, Seed: 101, board: o}); err != nil || !o.Truncated || len(o.Hits) != 0 {
		t.Fatal("exceeded observation budget")
	}
}

func TestPaired(t *testing.T) {
	a := &result{N: 3, Mean: 100, Values: []float64{80, 90, 130}}
	b := &result{N: 3, Mean: 110, Values: []float64{90, 100, 140}}
	m := measure(b, a, presets[0])
	if m.Delta != 10 || math.Abs(m.Margin) > 1e-8 {
		t.Fatal("invalid paired difference")
	}
	if _, err := dispatch(context.Background(), strings.NewReader(`{"operation":"match","uid":1}`), nil); err == nil {
		t.Fatal("unexpected field")
	}
}

func TestTeamBoard(t *testing.T) {
	handler := boardHandler()
	send := func(q query, status int) []byte {
		t.Helper()
		body, e := json.Marshal(q)
		if e != nil {
			t.Fatal(e)
		}
		req := httptest.NewRequest("POST", "/v1/sim/board", bytes.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		resp := httptest.NewRecorder()
		handler.ServeHTTP(resp, req)
		if resp.Code != status || resp.Header().Get("Cache-Control") != "no-store" {
			t.Fatalf("unexpected response %d", resp.Code)
		}
		return resp.Body.Bytes()
	}
	p := presets[0]
	team := synthetic(p)
	var box []ownership
	for i := range team {
		box = append(box, ownership{Key: p.Keys[i], Level: 90, Equipped: 5})
	}
	var matches []preset
	if json.Unmarshal(send(query{Operation: "match", Roster: box}, 200), &matches) != nil || len(matches) != 1 || matches[0].ID != p.ID {
		t.Fatal("match failed")
	}
	if string(send(query{Operation: "match", Roster: box[:3]}, 200)) != "[]\n" {
		t.Fatal("incomplete preset matched")
	}
	bad := synthetic(p)
	bad[0].Stats["option"] = 1
	send(query{Operation: "analyze", Preset: p.ID, Teams: [][]build{bad}}, http.StatusBadRequest)
	var result report
	if json.Unmarshal(send(query{Operation: "analyze", Preset: p.ID, Teams: [][]build{team}}, 200), &result) != nil || result.Observation == nil || result.Stress == nil || len(result.Results) != 1 || len(result.Probes) == 0 {
		t.Fatal("incomplete observation")
	}
	if json.Unmarshal(send(query{Operation: "compare", Preset: p.ID, Teams: [][]build{team, team}}, 200), &result) != nil || len(result.Results) != 2 || result.Results[1].Delta != 0 || result.Results[1].Margin != 0 {
		t.Fatal("paired builds differ")
	}
	share := query{Operation: "share", Preset: p.ID, Vote: &vote{Rank: 1, Band: 5}}
	var receipt struct {
		Receipt string `json:"receipt"`
	}
	data := send(share, 200)
	if json.Unmarshal(data, &receipt) != nil || len(receipt.Receipt) != 32 || bytes.Contains(data, []byte("reports")) {
		t.Fatal("wrong small sample response")
	}
	send(query{Operation: "withdraw", Receipt: receipt.Receipt}, 200)
	share.Roster = box
	send(share, 400)
}
