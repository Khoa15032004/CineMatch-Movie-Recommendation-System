from django.core.management.base import BaseCommand, CommandError
from pathlib import Path
import subprocess
import sys
import time


class Command(BaseCommand):
    help = 'Run isolated regression checks and save verification_report.txt.'

    def add_arguments(self, parser):
        modes = parser.add_mutually_exclusive_group()
        for mode in ('quick', 'full', 'benchmark'):
            modes.add_argument('--' + mode, action='store_true')

    def handle(self, *args, **opts):
        from django.conf import settings
        root = Path(settings.BASE_DIR)
        mode = 'benchmark' if opts['benchmark'] else 'full' if opts['full'] else 'quick'
        labels = ['recommender.tests_v' + v for v in ('522','523','53','531','532','533','534','54','55','56','561','57','58','59','591','592','60','602')]
        if mode == 'full':
            labels += ['recommender.tests_phase6', 'recommender.tests_v561_live']
        if mode == 'benchmark':
            labels = ['recommender.tests_v561.VerificationTests', 'recommender.tests_v58']
        commands = [['check'], ['test', *labels, '--noinput', '--verbosity=2']]
        report = [f'V6.0 verification: {mode}', 'Legacy offline tests retired; tests_v52, tests_evaluation and tests_recommendation not included; historical contracts require review.']
        required = ['recommender/recommendation_cache.py', 'recommender/explanations.py', 'recommender/cold_start.py', 'recommender/diversity_ranking.py', 'recommender/adaptive_hybrid.py', 'recommender/recommendation_engine.py']
        required += [label.replace('.', '/') + '.py' for label in labels if not label.endswith('VerificationTests')]
        missing = [name for name in required if not (root/name).is_file()]
        if missing:
            message = 'ERROR: Missing required files: ' + ', '.join(missing)
            (root/'verification_report.txt').write_text('\n'.join(report + [message]), encoding='utf-8')
            raise CommandError(message)
        failed = False
        for command in commands:
            start = time.perf_counter()
            p = subprocess.run([sys.executable, str(root/'manage.py'), *command, '--settings=movie_recommendation.verification_settings'], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
            line = f'{command[0]}: {"PASS" if p.returncode == 0 else "FAIL"} ({time.perf_counter()-start:.2f}s)'
            report.extend([line, p.stdout]); self.stdout.write(line); self.stdout.write(p.stdout)
            if command[0] == 'test':
                import re
                total = re.search(r'Ran (\d+) tests?', p.stdout)
                if total:
                    counts = {key: int(value) for key, value in re.findall(r'(failures|errors|skipped|expected failures|unexpected successes)=(\d+)', p.stdout)}
                    ran = int(total.group(1))
                    passed = ran - sum(counts.values())
                    summary = f'Summary: total={ran} PASS={passed} FAIL={counts.get("failures", 0)} ERROR={counts.get("errors", 0)} SKIP={counts.get("skipped", 0)} other={counts.get("expected failures", 0)+counts.get("unexpected successes", 0)}'
                    report.append(summary); self.stdout.write(summary)
            failed |= p.returncode != 0
        path = root/'verification_report.txt'
        path.write_text('\n'.join(report), encoding='utf-8')
        self.stdout.write(f'Report: {path}')
        if failed:
            raise CommandError('Verification failed; see report.')
