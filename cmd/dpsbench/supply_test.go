package main

import (
	"math"
	"reflect"
	"strings"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/attributes"
)

func TestProfileSupplyConservesEnergyAndHits(t *testing.T) {
	cfg := strings.Replace(profileParty, "active nicole;", "yelan add stats cr=1.0;\nactive nicole;", 1)
	q := request{Config: cfg, N: 4, Seed: 1143, Goal: "vaporize", Detail: true, Profile: true, Timing: true}
	old, err := trial(q)
	if err != nil {
		t.Fatal(err)
	}
	q.Supply = true
	out, err := trial(q)
	if err != nil {
		t.Fatal(err)
	}
	rows := out.Supply
	out.Supply = nil
	if !reflect.DeepEqual(old, out) || len(rows) != q.N {
		t.Fatal("particle observation changed simulation or missed a sample")
	}
	var qs, es, hydros [4]int
	var used float64
	for i, s := range rows {
		if len(s.Packets) != 1 || s.Packets[0].Source != "favonius-yelan" || s.Packets[0].Count != 3 {
			t.Fatalf("unexpected packets %+v", s.Packets)
		}
		dmg := 0.
		for j, m := range s.Members {
			if len(m.SwitchIn) == 0 || m.FavRaw <= 0 || m.FavUsed > m.FavRaw+1e-7 || m.FavUsed < 0 {
				t.Fatalf("invalid energy accounting %+v", m)
			}
			used += m.FavUsed
			qs[j] += len(m.Bursts)
			es[j] += len(m.Skills)
			hydros[j] += m.Hydro
			dmg += m.Damage
		}
		if math.Abs(dmg/120-out.Values[i]) > 1e-5 {
			t.Fatal("individual totals")
		}
	}
	if used <= 0 {
		t.Fatal("missing effective Favonius energy")
	}
	for j, m := range out.Members {
		if m.Bursts != qs[j] || m.Skills != es[j] || out.Profile.Members[j].Applied[attributes.Hydro.String()] != hydros[j] {
			t.Fatalf("support record differs for %d", j)
		}
	}
}
