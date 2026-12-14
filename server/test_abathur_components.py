"""Flight/ground and component market regression tests using deployed SC2 XML."""
from itertools import permutations
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
import unittest
import test_save_durability  # configure the portable game import path
import slay_abathur as ab
import slay_abathur_parts as lab
import slay_commanders
from shop import Shop


class Components(unittest.TestCase):
    def setUp(self):
        self.ctx=SimpleNamespace(slay_state={},slay_config=dict(run_seed=17,game_mode="adventure",
                                 commander_mode=True,commander_id="abathur"))
        self.rules=SimpleNamespace(state=lambda ctx:ctx.slay_state,
            victory_count=lambda ctx:ctx.slay_state.get("wins",0),enabled=lambda ctx:False,
            credits=lambda ctx:2000-ctx.slay_state.get("spent",0),_persist_state=lambda ctx:True,
            _request_live_item_refresh=lambda ctx:None)
        self.state=slay_commanders.data(self.rules,self.ctx)
        self.shop=Shop(self.rules,self.ctx)

    def test_real_shop_transactions(self):
        stock=lab.shelf(self.rules,self.ctx,5,self.shop.hold())
        self.assertEqual(len(stock),5)
        self.assertEqual(sum(n.startswith("ab_part::") for n in stock),3)
        self.shop.quoted_generation=0
        def quote(key):
            row=lab.entry(key,self.state)
            self.shop.quotes[key]=(key,row["price"],row["category"])
            return row["price"]
        quote(stock[0])
        with patch("slay_overmind.has",return_value=False):
            self.assertTrue(self.shop.lock(stock[0])[0])
        price=quote(stock[1])
        self.assertTrue(self.shop.buy(stock[1])[0])
        self.assertFalse(self.shop.buy(stock[1])[0])
        self.assertEqual(self.rules.credits(self.ctx),2000-price)
        self.assertEqual(lab.shelf(self.rules,self.ctx,5,self.shop.hold()),stock)
        self.assertEqual(self.state["ab_market"]["sold"],[stock[1]])
        self.assertIn(stock[1].split("::")[1],lab.inventory(self.state))
        cost=quote(stock[-1])
        self.assertTrue(self.shop.buy(stock[-1])[0])
        quote(stock[-1])
        self.assertFalse(self.shop.buy(stock[-1])[0])
        self.assertEqual(self.rules.credits(self.ctx),2000-price-cost)
        quote(stock[2])
        self.ctx.slay_state["wins"]=1
        self.assertFalse(self.shop.buy(stock[2])[0])
        new=lab.shelf(self.rules,self.ctx,5,self.shop.hold())
        self.assertEqual(new[0],stock[0])
        self.assertNotIn(stock[1],new)
        self.assertIn(stock[0],self.shop.hold()["used"])

    def test_extra_slot_is_not_a_free_refresh(self):
        hold=self.shop.hold()
        first=list(lab.shelf(self.rules,self.ctx,5,hold))
        sold=first[0]
        self.assertTrue(lab.purchase(self.rules,self.ctx,sold,lab.entry(sold,self.state)["price"],hold)[0])
        hold["pending"]=first[1]
        larger=lab.shelf(self.rules,self.ctx,6,hold)
        self.assertEqual(larger[:5],first)
        self.assertEqual(len(larger),6)
        self.assertEqual(self.state["ab_market"]["sold"],[sold])
        self.assertEqual(hold["pending"],first[1])
        self.assertNotEqual(larger[-1].split("::")[1],sold.split("::")[1])

    def test_expedition_price_and_receipt(self):
        import slay_adventure_shop as adv
        s,ctx=self.rules,self.ctx
        ctx.slay_config["game_mode"]="expedition"
        for field in ("nodes","shop_sections","price_for_item","shop_entry_display_name","shop_entry_description",
                      "shop_entry_icon","can_buy_shop_item","shop_render_states","purchase","shop_stock"):
            setattr(s,field,lambda *a:{})
        s.state_ready=lambda ctx:True
        s.endless_mode=lambda ctx:True
        s.completed_mission_ids=lambda ctx:[]
        s.chosen_path=lambda ctx:[1]
        adv.install(s)
        with patch("slay_tassadar.has",return_value=False),patch("slay_expedition.merchant_open",return_value=True),patch(
                "slay_relic_expansion.owned",side_effect=lambda s,ctx,k:k in {"notepad","membership_card","counterfeit_coin"}):
            stock=lab.shelf(s,ctx,5,self.shop.hold())
            key=max(stock,key=lambda k:lab.entry(k,self.state)["price"])
            amount=lab.entry(key,self.state)["price"]*75//100*7//10
            self.assertEqual(lab.quote(s,ctx,key,self.state),amount)
            self.assertTrue(lab.purchase(s,ctx,key,amount,self.shop.hold())[0])
            self.assertEqual(adv.economy(s,ctx)["coin_bought"],1)
            self.assertTrue(adv.economy(s,ctx)["membership_used"])
            self.assertEqual(s.state(ctx)["rooms"]["credit_bonus"],amount*15//100)

    def test_coop_commander_assets(self):
        import gzip, hashlib, json, re
        from pathlib import Path
        stage=Path(__file__).resolve().parents[1]/"apps/web/public/commander-stage/v1/Commanders"
        def data(name):
            return json.loads((stage/name).read_bytes())
        meta=data("abathur.json")
        bounds=data("framing.json")["actors"]["abathur"]
        self.assertIn("abathur",data("warp.json")["cues"])
        self.assertIn("abathur",data("manifest.json")["actors"])
        self.assertTrue(0<int(meta["introFrames"])<meta["frames"])
        self.assertEqual(bounds["vertices"],sum(p["n"] for p in meta["parts"]))
        self.assertEqual(bounds["vertices"],(stage/"bake/model-ao-abathur.bin").stat().st_size)
        size=meta["bones"]*meta["frames"]*64+sum(
            (56+8*p["uv1"]+8*p["uv2"])*p["n"]+2*p["indices"] for p in meta["parts"])
        self.assertEqual(len(gzip.decompress((stage/"abathur.skin.gz").read_bytes())),size)
        files={f["path"]:f["sha256"] for f in data("manifest.json")["files"]}
        materials=data("abathur.materials.json")
        for p in meta["parts"]:
            self.assertIn(p["material"]["name"],materials["materials"])
        paths=set(re.findall(r'materials/[^"]+\.png',json.dumps(materials)))
        self.assertTrue(paths)
        paths.update("portraits/abathur-"+crop+".webp" for crop in ("full","avatar","bust"))
        paths.update(("abathur.skin.gz","bake/model-ao-abathur.bin","abathur.materials.json","abathur.json"))
        for path in paths:
            self.assertEqual(hashlib.sha256((stage/path).read_bytes()).hexdigest(),files[path],path)

    def test_animated_mounts_and_materials(self):
        import json, struct, re
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        stage=root/"apps/web/public/commander-stage/v1/abathur/bodies"
        self.assertEqual(len(lab.PARTS),60)
        for part in lab.PARTS.values():
            self.assertTrue((ab.MODELS.parent/"slay_assets/icons"/("btn-"+part["icon"]+".png")).is_file(),part)
        for body in ab.BODIES:
            for mode in ("land","air"):
                path=ab.MODELS/(body+"-"+mode+".json")
                table=json.loads(path.read_text())
                self.assertEqual(len(table["donors"]),42)
                for mount,source in table["donors"].items():
                    self.assertIn(mount,table["groups"])
                    self.assertIn(source,table["textures"])
                    if body!="roach" or mode!="land":continue
                    key=mount.split(":")[-1]
                    slot=mount.split(":")[0] if ":" in mount else lab.PARTS[key]["slot"]
                    glb=(stage/("part-"+mount.replace(":","-")+".glb")).read_bytes()
                    gltf=json.loads(glb[20:20+struct.unpack_from("<I",glb,12)[0]])
                    bindings=gltf["nodes"][0]["extras"]["bindings"]
                    self.assertEqual(len(bindings),table["regions"].count(mount),mount)
                    count=0
                    for joint,start,length in bindings:
                        self.assertEqual(count,start)
                        self.assertTrue(joint.startswith("Bone"))
                        self.assertGreater(length,0)
                        count+=length
                    index=gltf["meshes"][0]["primitives"][0]["indices"]
                    self.assertEqual(count,gltf["accessors"][index]["count"])
                    plan=ab.validated(dict(body="leviathan",name="模型",parts={slot:key}))
                    textures={}
                    model=ab.model_bytes(plan,textures)
                    self.assertEqual(textures,{table["textures"][source]:source})
                    self.assertEqual(set(re.findall(rb"Wave[0-9A-F]\.dds",model)),{(t+".dds").encode() for t in textures})
                    self.assertIn(mount,ab.anatomy(plan)[0])

    def test_all_recipes_and_level_two(self):
        self.assertEqual(set(ab.BODIES),set(lab.FRAMES))
        self.assertEqual(len(set(row[1] for row in lab.FRAMES.values())),14)
        known=set(lab.PARTS)
        self.assertEqual(known,{key for pair in lab.PAIRS for key in pair["needs"]})
        for pair in lab.PAIRS:
            cases=[]
            for body in lab.FRAMES:
                for slots in permutations(lab.sockets(body),2):
                    if not all(lab.fits(slot,p) for slot,p in zip(slots,pair["needs"])):
                        continue
                    parts=dict(zip(slots,pair["needs"]))
                    if lab.cost(parts)>lab.FRAMES[body][2]:
                        continue
                    lab.validate({"ab_components":known},body,parts)
                    spec=lab.stats(body,parts,{})
                    self.assertIn(pair,spec["pairs"])
                    cases.append((body,parts))
            self.assertTrue(cases,pair)
            body,parts=cases[0]
            plan=dict(body=body,name="实验体",parts=parts,_ranks={k:2 for k in parts.values()})
            files=ab.catalog_changes(lambda _:None,{"2":plan})
            self.assertIn(pair["name"],files["zhCN.SC2Data/LocalizedData/GameStrings.txt"].decode())
            self.assertTrue(files[ab.ASSET+ab.KEY+"3.m3"].startswith(b"43DM"))
        for key,p in lab.PARTS.items():
            parts={p["slot"]:key}
            before=lab.stats("leviathan",parts,{})
            after=lab.stats("leviathan",parts,{key:2})
            self.assertNotEqual(before,after,key)
            self.assertFalse(lab.available({"ab_components":list(known),"ab_catalysts":dict.fromkeys(known,2)}))

    def test_new_assembly_economy_and_attack_modes(self):
        def plan(**parts):
            lab.validate({"ab_components":list(lab.PARTS)},"roach",parts)
            return dict(body="roach",name="实验体",parts=parts)
        plans={
            "2":plan(head="miner",legs="shins",flanks="vanes"),
            "3":plan(head="salvo",crown="fan",arms="reavers",extra="augers"),
            "4":plan(head="proboscis",crown="tiara",arms="reapers",extra="scythes"),
            "5":plan(head="salvo",crown="diadem",extra="lances",arms="pincers"),
        }
        plans["2"]["_ranks"]={"shins":2,"vanes":2,"miner":2}
        files=ab.catalog_changes(lambda _:None,plans)
        def tree(kind):
            return ET.fromstring(files["Base.SC2Data/GameData/"+kind+"Data.xml"])
        unit=tree("Unit").find(f"CUnit[@id='{ab.KEY}3']")
        self.assertEqual({cost.get("index"):cost.get("value") for cost in unit.findall("CostResource")},
                         {"Minerals":"60","Vespene":"0"})
        order=tree("Abil").find(f"CAbilTrain[@id='{ab.TRAIN}']/InfoArray[@index='Train3']")
        self.assertEqual(order.get("Time"),"14")
        effects=tree("Effect")
        for name,bonuses in [("4Shot",{}),("4Claw",{"Armored":11,"Mechanical":14}),
                            ("5Shot",{"Psionic":15,"Structure":18}),("5Claw",{"Light":15,"Biological":8})]:
            hit=effects.find(f"CEffectDamage[@id='{ab.KEY}{name}Damage']")
            self.assertEqual({a.get("index"):int(a.get("value")) for a in hit.findall("AttributeBonus")},bonuses)
        for mode,radius,fraction in [("Shot",2,.4),("Claw",2,.25)]:
            area=effects.find(f"CEffectDamage[@id='{ab.KEY}4{mode}Splash']/AreaArray")
            self.assertEqual(float(area.get("Fraction")),fraction)
            self.assertEqual(float(area.get("Radius")),radius)
        shot=tree("Weapon").find(f"CWeaponLegacy[@id='{ab.KEY}6Shot']")
        self.assertGreater(float(shot.find("Range").get("value")),float(shot.find("MinimumRange").get("value")))

    def test_every_component_has_a_shop_hint(self):
        self.assertEqual(len({p["id"] for p in lab.PAIRS}),len(lab.PAIRS))
        for key in lab.PARTS:
            self.assertIn("试试搭配",lab.entry("ab_part::"+key,{})["description"])

    def test_native_effects_and_deployment(self):
        self.state.update(ab_components=["siphon","plating","volatile","needle","anchor","tusks"],
                          ab_catalysts={"siphon":2,"plating":1})
        def save(i,parts):
            ab.save_plan(self.rules,self.ctx,dict(name="测试",body="roach",parts=parts),str(i))
        save(2,dict(head="siphon",flanks="plating",back="wings"))
        save(3,dict(crown="needle",flanks="volatile",legs="legs"))
        save(4,dict(legs="anchor",extra="tusks"))
        builds=ab.deployment(self.rules,self.ctx)
        self.assertEqual(builds["2"]["_ranks"],{"siphon":2,"plating":1})
        self.assertNotIn("_ranks",self.state["abathur_roster"]["2"])
        files=ab.catalog_changes(lambda _:None,builds)
        def tree(kind):
            return ET.fromstring(files["Base.SC2Data/GameData/"+kind+"Data.xml"])
        effects=tree("Effect")
        for i in (3,4,5):
            key=ab.KEY+str(i)
            unit=tree("Unit").find(f"CUnit[@id='{key}']")
            wid=unit.find("WeaponArray").get("Link")
            effect=tree("Weapon").find(f"CWeaponLegacy[@id='{wid}']/Effect").get("value")
            if i!=5:
                effect=effects.find(f"CEffectLaunchMissile[@id='{effect}']/ImpactEffect").get("value")
            hits=effects.find(f"CEffectSet[@id='{effect}']")
            self.assertIsNotNone(hits.find(f"EffectArray[@value='{wid}Damage']"))
            if i==3:
                self.assertEqual(unit.find("ShieldMax").get("value"),"65")
                self.assertIsNotNone(hits.find(f"EffectArray[@value='{key}Heal']"))
                heal=effects.find(f"CEffectModifyUnit[@id='{key}Heal']")
                self.assertEqual(heal.find("ImpactUnit").get("Value"),"Caster")
                self.assertEqual(heal.find("VitalArray[@index='Life']/Change").get("value"),"11")
                self.assertEqual(heal.find("VitalArray[@index='Shields']/Change").get("value"),"8")
            else:
                self.assertIsNotNone(hits.find(f"EffectArray[@value='{wid}Splash']"))
                splash=effects.find(f"CEffectDamage[@id='{wid}Splash']")
                self.assertEqual(splash.find("AreaArray").get("Radius"),"2.25" if i==4 else "1.5")
                self.assertIn("Ally,Neutral",splash.find("SearchFilters").get("value"))
                self.assertEqual(splash.find("ExcludeArray").get("Value"),"Target")

    def test_discovery_persists_after_delete(self):
        self.assertEqual(lab.discoveries(self.state),[])
        plan=dict(body="roach",name="掠空",parts=dict(arms="hooks",back="wings"))
        for _ in range(2):
            ab.save_plan(self.rules,self.ctx,plan,"2")
        ab.save_plan(self.rules,self.ctx,None,"2")
        self.assertEqual(lab.workshop(self.state)["discoveries"],["hooks+wings"])
        self.assertEqual(ab.deployment(self.rules,self.ctx),ab.DEFAULTS)

    def test_component_shapes_leave_rig_and_faces_intact(self):
        import struct
        for body in ab.BODIES:
            for key in lab.SHAPES:
                part=lab.PARTS[key]
                plan=dict(body=body,parts={part["slot"]:key})
                new=ab.model_bytes(plan)
                plan["parts"][part["slot"]]=part["mesh"]
                old=ab.model_bytes(plan)
                index,count=struct.unpack_from("<II",old,4)
                _,start,size,_=max((struct.unpack_from("<4sIII",old,index+i*16) for i in range(count)
                                  if old[index+i*16:index+i*16+4]==b"__8U"),key=lambda row:row[2])
                self.assertNotEqual(new,old,(body,key))
                self.assertEqual(new[:start],old[:start])
                self.assertEqual(new[start+size:],old[start+size:])
                for n in range(12,32):
                    self.assertEqual(new[start+n:start+size:32],old[start+n:start+size:32])

    def test_twins_do_not_trigger_on_single_item(self):
        twins = [p for p in lab.PAIRS if len(set(p["needs"]))==1]
        self.assertEqual(len(twins),11)
        for pair in twins:
            key=pair["needs"][0]
            one=lab.stats("overlord",dict(back=key),{})
            two=lab.stats("overlord",dict(back=key,spine=key),{})
            self.assertEqual(one["pairs"],[])
            self.assertEqual(two["pairs"],[pair])
            self.assertEqual(lab.cost(dict(back=key,spine=key)),2*lab.PARTS[key]["cost"])
        self.assertEqual(lab.stats("overlord",dict(back="optic",spine="optic"),{})["detector"],7)

    def test_native_detection_cap(self):
        stats=lab.stats("overlord",dict(back="optic",spine="optic",crown="sonar"),{})
        self.assertEqual(stats["detector"],13)
        self.assertEqual(len(stats["pairs"]),2)

    def test_server_guards(self):
        for body,parts in [("roach",dict(head="siphon")),("drone",dict(crown="crest")),
                           ("drone",dict(legs="legs",arms="hooks",head="jaws",back="wings"))]:
            with self.assertRaises(ValueError):
                ab.save_plan(self.rules,self.ctx,dict(name="越界",body=body,parts=parts),"2")
            self.assertEqual(ab.deployment(self.rules,self.ctx),ab.DEFAULTS)
        self.ctx.slay_config["commander_id"]="kerrigan"
        self.assertFalse(lab.enabled(self.ctx))
        self.assertFalse(lab.purchase(self.rules,self.ctx,"ab_part::spit",170,{})[0])
