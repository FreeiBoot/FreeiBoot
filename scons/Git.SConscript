import os
import re
import subprocess

def GetGitCommit():
	revision = os.environ.get('FREEIBOOT_BUILD_REVISION')
	if revision is None:
		revision = subprocess.check_output(['git', 'rev-parse', '--verify', 'HEAD'], encoding='ascii').strip()
	if not re.fullmatch(r'[0-9a-f]{40}', revision):
		raise ValueError('Expected a full Git SHA-1 for the FreeiBoot build revision')
	return revision[:7]
Export('GetGitCommit')
