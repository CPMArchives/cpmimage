# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent byte checks for the reviewed batch recovery building blocks."""
import hashlib
import unittest
import broker_check

class BatchRecoveryCheck(unittest.TestCase):
    setUp=broker_check.BrokerCheck.setUp
    tearDown=broker_check.BrokerCheck.tearDown
    request=broker_check.BrokerCheck.request
    opened=broker_check.BrokerCheck.opened

    def review(self,token,name='15TAIL.BIN'):
        manifest=self.request('comparison_manifest',session=token)['result']
        hashes=self.request('comparison_fingerprints',session=token,revision=manifest['revision'],names=[name])
        self.assertTrue(hashes['ok'],hashes)
        return manifest['revision'],hashes['result']['rows'][0]['sha256']

    def test_reviewed_content_is_verified_before_publication(self):
        token=self.opened();revision,digest=self.review(token);destination=self.directory/'recovered.bin'
        bad=self.request('comparison_recover',session=token,revision=revision,name='15TAIL.BIN',destination=str(destination),expected_sha256='0'*64)
        self.assertEqual(bad['error'],'stale_revision');self.assertFalse(destination.exists())
        good=self.request('comparison_recover',session=token,revision=revision,name='15TAIL.BIN',destination=str(destination),expected_sha256=digest)
        self.assertTrue(good['ok'],good);self.assertEqual(hashlib.sha256(destination.read_bytes()).hexdigest(),digest)
        collision=self.request('comparison_recover',session=token,revision=revision,name='15TAIL.BIN',destination=str(destination),expected_sha256=digest)
        self.assertEqual(collision['error'],'destination_exists');self.assertEqual(self.image.read_bytes(),self.before)

    def test_batch_import_preserves_bytes_users_attributes_and_discard(self):
        token=self.opened();revision,digest=self.review(token);payload=self.directory/'copy.bin'
        self.assertTrue(self.request('comparison_recover',session=token,revision=revision,name='15TAIL.BIN',destination=str(payload),expected_sha256=digest)['ok'])
        items=[dict(name=f'{user:02d}RECOVER.BIN',path=str(payload),text=False,replace=False,attributes=0x309) for user in (0,7)]
        imported=self.request('edit',session=token,revision=revision,confirmed=True,action='import',items=items)
        self.assertTrue(imported['ok'],imported)
        entries={row['name']:row for row in imported['result']['entries']}
        for user in (0,7):
            name=f'{user:02d}RECOVER.BIN';self.assertEqual(entries[name]['attr']&0x70f,0x309)
            output=self.directory/f'export-{user}.bin';result=self.request('export',session=token,name=name,destination=str(output))
            self.assertTrue(result['ok'],result);self.assertEqual(output.read_bytes(),payload.read_bytes())
        self.assertEqual(self.image.read_bytes(),self.before)
        self.assertTrue(self.request('discard',session=token)['ok'])
        names=[row['name'] for row in self.request('comparison_manifest',session=token)['result']['rows']]
        self.assertNotIn('00RECOVER.BIN',names);self.assertNotIn('07RECOVER.BIN',names)

    def test_failed_import_and_stale_review_do_not_publish_partial_changes(self):
        token=self.opened();revision,_=self.review(token);payload=self.directory/'input.bin';payload.write_bytes(b'X'*128)
        failed=self.request('edit',session=token,revision=revision,confirmed=True,action='import',items=[dict(name='00FIRST.BIN',path=str(payload)),dict(name='00BAD.BIN',path=str(self.directory/'missing'))])
        self.assertFalse(failed['ok']);manifest=self.request('comparison_manifest',session=token)['result']
        self.assertFalse(manifest['dirty']);self.assertNotIn('00FIRST.BIN',[row['name'] for row in manifest['rows']])
        changed=self.request('edit',session=token,confirmed=True,action='rename',name='15TAIL.BIN',target='15CHANGED.BIN');self.assertTrue(changed['ok'],changed)
        stale=self.request('edit',session=token,revision=revision,confirmed=True,action='import',items=[dict(name='00FIRST.BIN',path=str(payload))])
        self.assertEqual(stale['error'],'stale_revision');self.assertEqual(self.image.read_bytes(),self.before)

if __name__=='__main__':unittest.main(verbosity=2)
