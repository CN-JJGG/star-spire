"""1.1.0 merged release verification: author gameplay, preserved custom UI."""
from pathlib import Path
import ast,argparse,csv,importlib.util,json,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
VERSION="1.1.0"
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--archipelago',type=Path);parser.add_argument('--sc2',type=Path);args=parser.parse_args()
 author=module('slay_upstream_verify',ROOT/'verify_upstream_release.py')
 installer=module('slay_merged_installer',ROOT/'install_slay.py')
 author.check_python();author.check_embedded_gui_methods();author.check_installer_galaxy_postchecks(ROOT);author.check_installer_bundled_preinstall_postchecks(ROOT)
 assert (ROOT.parent/'VERSION.txt').read_text('utf-8').strip()==VERSION
 assert VERSION.encode('ascii') in (ROOT.parent/'SlayTheStarCraft.exe').read_bytes()
 for name in ('slay_the_starcraft.py','slay_launcher.py','generate_slay_run.py'):
  assert 'PACKAGE_VERSION = "1.1.0"' in (ROOT/name).read_text('utf-8')
 for name in ('verify_v1025_changes','verify_v1026_changes','verify_v1027_changes','verify_v1028_changes','verify_v1029_changes','verify_v10210_changes','verify_v10211_changes','verify_v10213_changes','verify_v10214_changes','verify_v10215_changes','verify_v10216_changes','verify_v10217_changes'):
  getattr(author,name)(ROOT)
 author.check_catalog(ROOT/'EFFECT_CATALOG.csv',('Title','Mutation or Blessing','Description','Severity'))
 author.check_catalog(ROOT/'BOON_CATALOG.csv',('Boon Title','Description','Cost'))
 ET.parse(ROOT/'APRogueData.xml')
 assert 'slay_battle_potions.install' in (ROOT/'slay_the_starcraft.py').read_text('utf-8')
 assert (ROOT/'slay_native_potion_strings.json').is_file()
 if args.archipelago:
  installer.validate_client((args.archipelago/'worlds/sc2/client.py').read_text('utf-8'))
  installer.validate_gui((args.archipelago/'worlds/sc2/client_gui.py').read_text('utf-8'))
 if args.sc2:
  lib=args.sc2/'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Data/LibABFE498B.galaxy'
  installer.validate_galaxy(lib.read_text('utf-8-sig'),(ROOT/'APRogue.galaxy').read_text('utf-8-sig'))
 print('Slay the StarCraft 1.1.0 merged release verification passed.')
if __name__=='__main__':main()
