import tempfile
from pathlib import Path
import unittest
from scripts import investing_skills as skills


class InvestingSkills(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root/'demo'
        self.folder.mkdir()
        self.file = self.folder/'SKILL.md'
        self.file.write_text('---\nname: demo\ndescription: run examples\n---\nRun demo.\n')

    def test_safe_repeat(self):
        dst = self.root/'nested/demo'
        for _ in range(2):
            skills.link(self.folder,dst)
        self.assertEqual(dst.resolve(), self.folder)
        self.assertFalse(dst.readlink().is_absolute())
        with self.assertRaises(ValueError):
            skills.link(self.root/'another',dst)

    def test_broken_link_not_overwritten(self):
        dst = self.root/'old'
        dst.symlink_to('missing')
        with self.assertRaises(ValueError):
            skills.link(self.folder,dst)
        self.assertEqual(str(dst.readlink()),'missing')

    def test_bad_metadata(self):
        for bad in ['name: demo','name: demo\ndescription: [','name: other\ndescription: yes',
                    'name: demo\ndescription: ""']:
            self.file.write_text('---\n'+bad+'\n---\nRun.')
            self.assertRaises(ValueError,skills.audit,self.folder,self.root)

    def test_refs(self):
        self.assertEqual(skills.audit(self.folder,self.root),'demo')
        self.file.write_text(self.file.read_text()+'[guide](references/demo.md) python3 scripts/check.py')
        self.assertRaisesRegex(ValueError,'missing link',skills.audit,self.folder,self.root)
        (self.folder/'references').mkdir()
        (self.folder/'references/demo.md').touch()
        self.assertRaisesRegex(ValueError,'missing reference',skills.audit,self.folder,self.root)

    def test_checkout(self):
        folders = skills.sources()
        self.assertLessEqual(skills.REQUIRED,{p.name for p in folders})
        for folder in folders:
            if folder.name not in skills.GLOBAL:
                dst = skills.PROJECT/folder.name
                self.assertTrue(dst.is_symlink())
                self.assertEqual(dst.resolve(),folder)

    def test_no_redirect(self):
        (self.root/'.agents').symlink_to(self.folder,target_is_directory=True)
        with self.assertRaises(ValueError):
            skills.boundary(self.root/'.agents/skills')

    def test_missing_module(self):
        self.file.write_text(self.file.read_text()+' python3 -m research.gone')
        self.assertRaisesRegex(ValueError,'missing module',skills.audit,self.folder,self.root)

    def test_conflict_and_native_failure_leave_no_partial_install(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        project = self.root/'.agents/skills'
        project.mkdir(parents=True)
        other = self.root/'second'
        other.mkdir()
        (other/'SKILL.md').write_text(self.file.read_text().replace('demo','second'))
        conflict = project/'second'
        conflict.mkdir()
        with patch.multiple(skills, ROOT=self.root, PROJECT=project, USER=self.root/'u/.agents/skills',
                            LEGACY=self.root/'legacy', REQUIRED={'demo','second'}, GLOBAL=set()), \
             patch.object(skills,'sources',return_value=[self.folder,other]), \
             patch('sys.argv',['skills','install']), redirect_stdout(StringIO()), \
             patch.object(skills,'native',return_value={}) as rpc:
            self.assertEqual(skills.main(),1)
            self.assertFalse((project/'demo').is_symlink())
            self.assertTrue(conflict.is_dir())
            conflict.rmdir()
            def incomplete(paths):
                self.assertTrue((project/'demo').is_symlink())
                self.assertTrue((project/'second').is_symlink())
                return {path:{} for path in paths}
            rpc.side_effect=incomplete
            self.assertEqual(skills.main(),1)
            self.assertFalse(list(project.iterdir()))
            self.assertEqual(rpc.call_count,2)
