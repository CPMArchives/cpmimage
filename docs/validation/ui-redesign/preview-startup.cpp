        QObject::connect(&window, &Window::completed, &window, [&window](bool ok) {
            if (!ok) return;
            QTimer::singleShot(0, &window, [&window] {
                window.findChild<QAction *>("physicalDiskInspectorAction")->trigger();
                auto *wait = new QTimer(&window);wait->setInterval(200);
                QObject::connect(wait,&QTimer::timeout,&window,[&window,wait]{
                    auto *physical=window.findChild<QDialog *>("physicalDiskInspector");
                    if(!physical)return;
                    if(wait->property("focusedTrack").toBool()==false){auto *tracks=physical->findChild<QComboBox *>("physicalDiskTrack");if(tracks->count()>48)tracks->setCurrentIndex(48);wait->setProperty("focusedTrack",true);return;}
                    auto *bytes=physical->findChild<QPlainTextEdit *>("physicalDiskBytes");if(!bytes||bytes->toPlainText().isEmpty())return;
                    physical->grab().save("/tmp/cpmwb-ui-redesign-physical.png");wait->stop();wait->deleteLater();
                    window.findChild<QAction *>("investigateFormatAction")->trigger();
                    window.findChild<QAction *>("diskFormatEditorAction")->trigger();
                    auto *editor=window.findChild<QDialog *>("diskFormatEditor");if(!editor)return;
                    auto *ready=new QTimer(editor);ready->setInterval(200);ready->setProperty("stage",0);
                    QObject::connect(ready,&QTimer::timeout,editor,[editor,ready]{
                        auto *records=editor->findChild<QComboBox *>("diskFormatRecords");auto *name=editor->findChild<QLineEdit *>("diskFormatIdentifier");
                        if(ready->property("stage").toInt()==0){const int index=records->findData("ibm-3740");if(index<0)return;records->setCurrentIndex(index);emit records->activated(index);ready->setProperty("stage",1);return;}
                        if(name->text()!="ibm-3740"||name->isEnabled())return;
                        // Display an unchanged catalogue entry; preview startup must not create an unsaved draft.
                        editor->setWindowTitle("Format Editor — UI Redesign Preview");editor->grab().save("/tmp/cpmwb-ui-redesign-editor.png");
                        QFile marker("/tmp/cpmwb-ui-redesign-launched.json");if(marker.open(QIODevice::WriteOnly))marker.write("{\"physical_inspector\":true,\"investigation\":true,\"editor\":true}");
                        ready->stop();ready->deleteLater();editor->raise();editor->activateWindow();
                    });ready->start();
                });wait->start();
            });
        }, Qt::SingleShotConnection);
