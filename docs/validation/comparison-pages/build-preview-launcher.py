from pathlib import Path
import subprocess,shlex
r=Path('/Users/nathanael/.codex/worktrees/v07-workspace/cpmimage-review');b=Path('/tmp/cpmwb-comparison-pages-build');s=(r/'prototype/src/main.cpp').read_text()
# A preview-only launch driver opens the existing demo after the normal startup image loads.
needle='        window.inspectImage(image.path, image.format, image.container);'
s=s.replace(needle,'''        QObject::connect(&window, &Window::completed, &window, [&window](bool ok) {
            if (!ok) return;
            QTimer::singleShot(0, &window, [&window] {
                window.findChild<QAction *>("physicalCompareAction")->trigger();
                auto *dialog = window.findChild<QDialog *>("physicalComparison");
                if (!dialog) return;
                dialog->setWindowTitle("Compare Physical Captures — Four-page Preview");
                dialog->findChild<QLineEdit *>("physicalLeft")->setText("/Users/nathanael/Documents/ChatGPT/M Image Workbench/physical-inspector-links-preview/Comparison-Left.IMD");
                dialog->findChild<QLineEdit *>("physicalRight")->setText("/Users/nathanael/Documents/ChatGPT/M Image Workbench/physical-inspector-links-preview/Comparison-Right.IMD");
                dialog->findChild<QPushButton *>("physicalCompareRun")->click();
                dialog->raise(); dialog->activateWindow();
                auto *ready = new QTimer(dialog); ready->setInterval(250);
                QObject::connect(ready, &QTimer::timeout, dialog, [dialog, ready] {
                    const int rows = dialog->findChild<QTableWidget *>("physicalComparisonRows")->rowCount();
                    if (!rows || !dialog->findChild<QPushButton *>("physicalCompareRun")->isEnabled()) return;
                    QFile marker("/tmp/cpmwb-comparison-pages-launched.json");
                    if (marker.open(QIODevice::WriteOnly)) marker.write(QJsonDocument(QJsonObject{{"comparison_rows", rows}, {"title", dialog->windowTitle()}}).toJson());
                    dialog->grab().save("/tmp/cpmwb-comparison-pages-live.png"); ready->stop(); ready->deleteLater();
                });
                ready->start();
            });
        }, Qt::SingleShotConnection);
'''+needle)
p=b/'preview-main.cpp';p.write_text('#include <QFile>\n#include <QTableWidget>\n#include <QLineEdit>\n#include <QPushButton>\n'+s)
flags={}
for line in (b/'CMakeFiles/cpmimage-review.dir/flags.make').read_text().splitlines():
 if ' = ' in line:
  key,value=line.split(' = ',1);flags[key]=value
args=['/usr/bin/c++',*shlex.split(flags['CXX_DEFINES']),*shlex.split(flags['CXX_INCLUDES']),*shlex.split(flags['CXX_FLAGS']),'-I'+str(r/'prototype/src'),'-c',str(p),'-o',str(b/'preview-main.o')]
subprocess.run(args,check=True)
args=shlex.split((b/'CMakeFiles/cpmimage-review.dir/link.txt').read_text());args=[str(b/'preview-main.o') if x=='CMakeFiles/cpmimage-review.dir/src/main.cpp.o' else x for x in args];args[args.index('-o')+1]=str(b/'comparison-pages-preview');subprocess.run(args,cwd=b,check=True)
print(b/'comparison-pages-preview')
