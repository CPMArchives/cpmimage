# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise real bundled commands, explicit ownership and source preservation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(os.environ['CPMIMAGE_ROOT'])
sys.path.insert(0, str(ROOT/'prototype'))
from command_console import catalogue, argument_paths
from source_ownership import Ownership
import broker_check
import catalogue as disk_catalogue

UTILITIES = Path(os.environ['CPMIMAGE_UTILITIES'])

class CommandConsoleCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.image = self.directory/'image ü with spaces.raw'
        shutil.copyfile(ROOT/'fixtures/ibm3740-independent.raw', self.image)
        self.before = self.image.read_bytes()

    def tearDown(self):
        self.temp.cleanup()

    def run_command(self, name, args, **values):
        spec = dict(command=name, arguments=args, cwd=str(self.directory), utilities=str(UTILITIES),
                    diskdefs=str(ROOT/'fixtures/diskdefs'), helper=os.environ['CPMIMAGE_HELPER'],
                    protected=[], confirmed=False)
        spec.update(values)
        return subprocess.run([sys.executable, '-I', '-B', str(ROOT/'prototype/command_console.py')],
                              input=(json.dumps(spec)+'\n').encode(), capture_output=True, timeout=20)

    def test_direct_listing_and_export_with_quoted_path_values(self):
        result = self.run_command('cpmls', ['-f', 'ibm-3740', '-u', str(self.image)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'BINARY.BIN', result.stdout)
        output = self.directory/'export ü.bin'
        result = self.run_command('cpmcp', ['-f','ibm-3740',str(self.image),'0:BINARY.BIN',str(output)], confirmed=True, protected=[str(self.image)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.stat().st_size, 512)
        self.assertEqual(self.image.read_bytes(), self.before)

    def test_export_directory_does_not_block_unrelated_open_image(self):
        result=self.run_command('cpmcp',['-f','ibm-3740',str(self.image),'0:BINARY.BIN',str(self.directory)],confirmed=True,protected=[str(self.image)])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((self.directory/'binary.bin').stat().st_size,512)
        self.assertEqual(self.image.read_bytes(),self.before)

    def test_open_image_and_hardlink_are_protected(self):
        for target in (self.image, self.directory/'alias.raw'):
            if target != self.image:
                try: os.link(self.image, target)
                except OSError: continue
            result = self.run_command('cpmrm', ['-f','ibm-3740',str(target),'0:BINARY.BIN'], confirmed=True, protected=[str(self.image)])
            self.assertEqual(result.returncode,2)
            self.assertIn(b'open in Workbench', result.stderr)
            self.assertEqual(self.image.read_bytes(), self.before)

    def test_other_session_ownership_prevents_modification(self):
        with Ownership(self.image, Path.home()/'.cpmimage'/'ownership'):
            result = self.run_command('cpmrm', ['-f','ibm-3740',str(self.image),'0:BINARY.BIN'], confirmed=True)
        self.assertEqual(result.returncode,2)
        self.assertIn(b'ownership', result.stderr)
        self.assertEqual(self.image.read_bytes(), self.before)

    def test_confirmation_and_allowlist(self):
        refused = self.run_command('cpmrm', ['-f','ibm-3740',str(self.image),'0:BINARY.BIN'])
        self.assertEqual(refused.returncode,2)
        for command in ('sh','../cpmls','cmd.exe'):
            self.assertEqual(self.run_command(command,[]).returncode,2)
        self.assertEqual(self.image.read_bytes(),self.before)

    def test_modifying_open_source_edits_new_copy_even_with_session_lock(self):
        copy=self.directory/'edited copy ü.raw'
        args=['-f','ibm-3740',str(self.image),'0:BINARY.BIN']
        plan=self.run_command('cpmrm',args,confirmed=True,active_image=str(self.image),plan_only=True,protected=[str(self.image)])
        self.assertEqual(plan.returncode,0,plan.stderr)
        self.assertTrue(json.loads(plan.stdout)['copy_needed'])
        self.assertFalse(copy.exists())
        with Ownership(self.image,Path.home()/'.cpmimage'/'ownership'):
            result=self.run_command('cpmrm',args,confirmed=True,active_image=str(self.image),copy_destination=str(copy),protected=[str(self.image)])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.image.read_bytes(),self.before)
        self.assertNotEqual(copy.read_bytes(),self.before)
        listing=self.run_command('cpmls',['-f','ibm-3740',str(copy)])
        self.assertNotIn(b'0:',listing.stdout)
        self.assertIn(b'7:',listing.stdout)

    def test_copy_destination_is_never_overwritten(self):
        copy=self.directory/'existing.raw';copy.write_bytes(b'keep these bytes')
        result=self.run_command('cpmrm',['-f','ibm-3740',str(self.image),'0:BINARY.BIN'],confirmed=True,active_image=str(self.image),copy_destination=str(copy),protected=[str(self.image)])
        self.assertEqual(result.returncode,2)
        self.assertEqual(copy.read_bytes(),b'keep these bytes')
        self.assertEqual(self.image.read_bytes(),self.before)

    def test_export_and_read_check_do_not_request_image_copy(self):
        for name,args in [('fsck.cpm',['-n','-f','ibm-3740',str(self.image)]),('cpmcp',['-f','ibm-3740',str(self.image),'0:BINARY.BIN',str(self.directory/'export.bin')])]:
            result=self.run_command(name,args,active_image=str(self.image),plan_only=True,protected=[str(self.image)])
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertFalse(json.loads(result.stdout)['copy_needed'])
        self.assertEqual(self.image.read_bytes(),self.before)

    def test_read_only_filesystem_check_accepts_open_source(self):
        result=self.run_command('fsck.cpm',['-n','-f','ibm-3740',str(self.image)],protected=[str(self.image)])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.image.read_bytes(),self.before)

    def test_closed_image_can_be_modified_and_lock_is_released(self):
        result=self.run_command('cpmrm',['-f','ibm-3740',str(self.image),'0:BINARY.BIN'],confirmed=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotEqual(self.image.read_bytes(),self.before)
        with Ownership(self.image,Path.home()/'.cpmimage'/'ownership'):
            pass
        result=self.run_command('cpmls',['-f','ibm-3740',str(self.image)])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotIn(b'0:',result.stdout)
        self.assertIn(b'7:',result.stdout)

    def test_native_failure_and_literal_shell_characters(self):
        result=self.run_command('cpmls',['-f','not-a-format',str(self.image)])
        self.assertNotEqual(result.returncode,0)
        marker=self.directory/'should-not-exist'
        result=self.run_command('cpmls',['-f','ibm-3740',str(self.image),'$(touch '+str(marker)+')'])
        self.assertFalse(marker.exists())
        self.assertEqual(self.image.read_bytes(), self.before)

    def test_catalogue_and_attached_output_paths(self):
        commands={c['name']:c for c in catalogue()}
        self.assertEqual(len(commands),23)
        self.assertIn('output.txt',argument_paths(commands['imdu'],['input.imd','-EC=output.txt']))
        self.assertIn('boot.bin',argument_paths(commands['mkfs.cpm'],['-b','boot.bin','new.raw']))

class ConsoleContextCheck(unittest.TestCase):
    setUp = broker_check.BrokerCheck.setUp
    tearDown = broker_check.BrokerCheck.tearDown
    request = broker_check.BrokerCheck.request
    opened = broker_check.BrokerCheck.opened

    def test_effective_catalogue_includes_active_session_definition(self):
        token = self.opened()
        blocks = disk_catalogue.definitions(disk_catalogue.read_text(ROOT/'fixtures/diskdefs'), bundled=True)
        custom = blocks['ibm-3740'].replace('diskdef ibm-3740', 'diskdef console-custom')
        path = self.directory/'custom-diskdefs'; path.write_text(custom)
        loaded = self.request('catalogue', path=str(path))
        self.assertTrue(loaded['ok'], loaded)
        context = self.request('console_context')
        self.assertTrue(context['ok'], context)
        self.assertIn('diskdef console-custom', context['result']['definitions'])
        self.assertIn('diskdef ibm-3740', context['result']['definitions'])
        self.assertNotIn(str(self.directory), context['result']['definitions'])
        self.assertTrue(self.request('export',session=token,name='00BINARY.BIN',destination=str(self.directory/'export'))['ok'])
        self.assertEqual(self.image.read_bytes(), self.before)

if __name__=='__main__':
    unittest.main(verbosity=2)
