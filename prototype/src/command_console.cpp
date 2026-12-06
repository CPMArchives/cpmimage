// SPDX-License-Identifier: GPL-3.0-or-later
#include "command_console.h"
#include <QApplication>
#include <QClipboard>
#include <QCloseEvent>
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <utility>
#include <QFileDialog>
#include <QFontDatabase>
#include <QHBoxLayout>
#include <QJsonDocument>
#include <QKeyEvent>
#include <QInputMethodEvent>
#include <QLabel>
#include <QListWidget>
#include <QMessageBox>
#include <QPainter>
#include <QPlainTextEdit>
#include <QPushButton>
#include <QScrollBar>
#include <QSettings>
#include <QSignalBlocker>
#include <QSplitter>
#include <QTextCursor>
#include <QTimer>
#include <QVBoxLayout>
#ifdef Q_OS_WIN
#include <windows.h>
#else
#include <signal.h>
#endif

void ConsoleLine::paintEvent(QPaintEvent *event) {
    QLineEdit::paintEvent(event);
    if(composing || ghost.isEmpty() || cursorPosition()!=text().size() || hasSelectedText())return;
    QPainter painter(this);painter.setClipRect(rect().adjusted(5,2,-5,-2));
    painter.setPen(palette().color(QPalette::Disabled,QPalette::Text));
    auto point=cursorRect().bottomLeft();point.setY(point.y()-fontMetrics().descent());
    painter.drawText(point,ghost);
}
void ConsoleLine::inputMethodEvent(QInputMethodEvent *event){composing=!event->preeditString().isEmpty();QLineEdit::inputMethodEvent(event);update();}
QStringList CommandConsole::words(const QString &line,bool *complete) {
    QStringList result;QString word;QChar quoted;bool started=false;
    for(qsizetype i=0;i<line.size();++i) {
        const auto c=line[i];
        if(c=='\\' && i+1<line.size() && (line[i+1]=='"' || (!quoted.isNull() && line[i+1]=='\\'))) {word+=line[++i];started=true;}
        else if(!quoted.isNull()) {if(c==quoted)quoted=QChar();else word+=c;started=true;}
        else if(c=='"' || c=='\''){quoted=c;started=true;}
        else if(c.isSpace()){if(started){result<<word;word.clear();started=false;}}
        else {word+=c;started=true;}
    }
    if(started)result<<word;
    if(complete)*complete=quoted.isNull();return result;
}
QString CommandConsole::quote(const QString &value) {
    if(!value.isEmpty() && !value.contains(' ') && !value.contains('\t') && !value.contains('"') && !value.contains('\''))return value;
    QString escaped=value;escaped.replace('\\',"\\\\");escaped.replace('"',"\\\"");return '"'+escaped+'"';
}
CommandConsole::CommandConsole(RuntimePaths paths,Context context,std::function<QStringList()> protectedImages,QWidget *parent)
 : QDialog(parent),paths(std::move(paths)),context(std::move(context)),protectedImages(std::move(protectedImages)) {
    setObjectName("commandConsole");setWindowTitle("Command Console");resize(920,740);setAttribute(Qt::WA_DeleteOnClose);
    auto *layout=new QVBoxLayout(this);
    auto *identity=new QLabel(this->context.image.isEmpty()?"No image context — choose arguments below.":
        "Source image: "+this->context.image+"\nFormat: "+this->context.format+(this->context.dirty?" · Unsaved private edits are NOT included.":" · Commands use the saved source image."));
    identity->setTextFormat(Qt::PlainText);identity->setWordWrap(true);identity->setTextInteractionFlags(Qt::TextSelectableByMouse);layout->addWidget(identity);
    auto *cwdRow=new QHBoxLayout;auto *cwdLabel=new QLabel("Working directory:");directory=new QLineEdit;
    directory->setObjectName("consoleDirectory");cwdLabel->setBuddy(directory);
    directory->setText(this->context.image.isEmpty()?QDir::homePath():QFileInfo(this->context.image).absolutePath());
    auto *browse=new QPushButton("Choose…");browse->setAutoDefault(false);cwdRow->addWidget(cwdLabel);cwdRow->addWidget(directory,1);cwdRow->addWidget(browse);layout->addLayout(cwdRow);
    connect(browse,&QPushButton::clicked,this,[this]{const auto dir=QFileDialog::getExistingDirectory(this,"Working directory",directory->text());if(!dir.isEmpty())directory->setText(dir);});
    connect(directory,&QLineEdit::textChanged,this,[this]{refresh();});
    auto *vertical=new QSplitter(Qt::Vertical);transcript=new QPlainTextEdit;transcript->setObjectName("consoleTranscript");transcript->setReadOnly(true);transcript->setMaximumBlockCount(20000);transcript->setFont(QFontDatabase::systemFont(QFontDatabase::FixedFont));transcript->setAccessibleName("Console scrollback: commands and output");
    auto *upper=new QWidget;auto *upperLayout=new QVBoxLayout(upper);upperLayout->setContentsMargins(0,0,0,0);upperLayout->addWidget(transcript,1);
    auto *prompt=new QHBoxLayout;auto *promptLabel=new QLabel(">");line=new ConsoleLine;line->setObjectName("consoleInput");line->setFont(transcript->font());line->setAccessibleName("Command line");line->setPlaceholderText("Type a command; ↑/↓ selects, → accepts, Enter runs");prompt->addWidget(promptLabel);prompt->addWidget(line,1);upperLayout->addLayout(prompt);vertical->addWidget(upper);
    auto *lower=new QSplitter(Qt::Horizontal);suggestions=new QListWidget;suggestions->setObjectName("consoleSuggestions");suggestions->setAccessibleName("Filtered command and argument suggestions");help=new QPlainTextEdit;help->setObjectName("consoleHelp");help->setReadOnly(true);help->setAccessibleName("Context-sensitive command help");lower->addWidget(suggestions);lower->addWidget(help);lower->setSizes({330,530});vertical->addWidget(lower);vertical->setSizes({430,230});layout->addWidget(vertical,1);
    helpSearch=new QLineEdit;helpSearch->setObjectName("consoleHelpSearch");helpSearch->setPlaceholderText("Filter suggestions and help…");helpSearch->setClearButtonEnabled(true);helpSearch->setAccessibleName("Search console help");layout->addWidget(helpSearch);connect(helpSearch,&QLineEdit::textChanged,this,[this]{refresh();});
    state=new QLabel("Ready");state->setObjectName("consoleState");state->setWordWrap(true);layout->addWidget(state);
    auto *buttons=new QHBoxLayout;auto *copy=new QPushButton("Copy transcript");copy->setObjectName("consoleCopy");copy->setToolTip("Copy all retained commands and output. Select text in the transcript to copy a passage.");
    auto *previous=new QPushButton("Previous command");auto *next=new QPushButton("Next command");runButton=new QPushButton("Run");runButton->setObjectName("consoleRun");stopButton=new QPushButton("Cancel command");stopButton->setObjectName("consoleCancel");stopButton->setEnabled(false);auto *close=new QPushButton("Close");
    for(auto *button:{copy,previous,next,runButton,stopButton,close}){buttons->addWidget(button);button->setAutoDefault(false);}layout->addLayout(buttons);
    QFile data(QDir(this->paths.root).filePath("prototype/console_commands.json"));
    if(data.open(QIODevice::ReadOnly)){const auto catalogue=QJsonDocument::fromJson(data.readAll()).object();commands=catalogue["commands"].toArray();libFormats=catalogue["libdsk_formats"].toArray();drivers=catalogue["drivers"].toArray();}
    if(commands.isEmpty()){runButton->setEnabled(false);state->setText("Command catalogue is missing. Restore the complete application package.");}
    if(!this->context.definitions.isEmpty()) {
        QFile definitions(catalogueDirectory.filePath("diskdefs"));
        const auto encoded=this->context.definitions.toUtf8();
        if(catalogueDirectory.isValid() && definitions.open(QIODevice::WriteOnly) && definitions.write(encoded)==encoded.size() && definitions.flush())
            this->context.catalogue=definitions.fileName();
        else {runButton->setEnabled(false);state->setText("Cannot prepare the active diskdefs catalogue.");}
    }
    settings=this->context.settingsFile.isEmpty()?std::make_unique<QSettings>("CPMArchives","cpmimage"):std::make_unique<QSettings>(this->context.settingsFile,QSettings::IniFormat);historyLines=settings->value("console/history").toStringList();historyIndex=historyLines.size();
    line->installEventFilter(this);suggestions->installEventFilter(this);
    connect(line,&QLineEdit::textEdited,this,[this]{dismissed=false;refresh();});
    connect(line,&QLineEdit::cursorPositionChanged,this,[this]{line->update();});
    connect(suggestions,&QListWidget::currentRowChanged,this,&CommandConsole::selectSuggestion);
    connect(suggestions,&QListWidget::itemDoubleClicked,this,[this]{acceptSuggestion();line->setFocus();});
    connect(copy,&QPushButton::clicked,this,[this]{QApplication::clipboard()->setText(transcript->toPlainText());});
    connect(previous,&QPushButton::clicked,this,[this]{history(-1);});connect(next,&QPushButton::clicked,this,[this]{history(1);});
    connect(runButton,&QPushButton::clicked,this,&CommandConsole::execute);connect(stopButton,&QPushButton::clicked,this,&CommandConsole::cancel);connect(close,&QPushButton::clicked,this,&QDialog::close);
    process.setProcessChannelMode(QProcess::MergedChannels);
#ifndef Q_OS_WIN
    process.setUnixProcessParameters(QProcess::UnixProcessFlag::CreateNewSession);
#endif
    connect(&process,&QProcess::started,this,[this]{if(!contain()){append("Cannot contain the command process tree.\n");cancel();return;}process.write(launch);launch.clear();});
    connect(&process,&QProcess::readyReadStandardOutput,this,[this]{append(decoder.decode(process.readAllStandardOutput()));});
    connect(&process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,&CommandConsole::finished);
    connect(&process,&QProcess::errorOccurred,this,[this](QProcess::ProcessError error){if(error==QProcess::FailedToStart){append(process.errorString()+"\n");finished(127,QProcess::CrashExit);}});
    append("Bundled cpmtools · LibDsk · ImageDisk\n↑/↓ suggestions · → accept · "
#ifdef Q_OS_MACOS
    "Cmd+↑/↓ history"
#else
    "Ctrl+↑/↓ history"
#endif
    " · Enter run/send input · Escape dismiss\nScrollback retains the latest 20,000 lines. No shell expansion, pipes or redirection.\n\n");
    refresh();line->setFocus();
}
CommandConsole::~CommandConsole(){if(process.state()!=QProcess::NotRunning){cancel();process.waitForFinished(3000);}
#ifdef Q_OS_WIN
 if(job)CloseHandle(static_cast<HANDLE>(job));
#endif
}
void CommandConsole::append(const QString &text){auto *bar=transcript->verticalScrollBar();const bool bottom=bar->value()>=bar->maximum()-2;auto cursor=transcript->textCursor();cursor.movePosition(QTextCursor::End);cursor.insertText(text);if(bottom)bar->setValue(bar->maximum());}
void CommandConsole::selectSuggestion(int row){line->ghost.clear();if(row>=0 && row<choices.size()){const auto &c=choices[row];if(c.first.startsWith(line->text()))line->ghost=c.first.mid(line->text().size());help->setPlainText(c.second);}line->setProperty("completion",row>=0 && row<choices.size()?choices[row].first:QString());line->update();}
void CommandConsole::refresh(){
 const QSignalBlocker block(suggestions);suggestions->clear();choices.clear();line->ghost.clear();line->setProperty("completion",QString());
 if(dismissed || process.state()!=QProcess::NotRunning){help->setPlainText(process.state()!=QProcess::NotRunning?"Command running. Enter sends a line of input; Cancel stops its process tree.":"Suggestions dismissed. Continue typing to show them.");line->update();return;}
 const QString input=line->text();auto tokens=words(input);const bool boundary=input.isEmpty() || input.back().isSpace();QString partial,valuePrefix;auto committed=tokens;if(!boundary && !committed.isEmpty())partial=committed.takeLast();
 const auto add=[&](QString token,QString description){if(!helpSearch->text().isEmpty() && !(token+"\n"+description).contains(helpSearch->text(),Qt::CaseInsensitive))return;const auto decoded=words(token);if(!token.startsWith(partial,Qt::CaseInsensitive) && (decoded.isEmpty() || !decoded.first().startsWith(partial,Qt::CaseInsensitive)))return;QString prefix;for(const auto &w:committed)prefix+=quote(w)+' ';choices.append({prefix+valuePrefix+token,description});suggestions->addItem(valuePrefix+token);};
 if(committed.isEmpty()) {for(const auto &value:commands){const auto c=value.toObject();add(c["name"].toString(),c["summary"].toString()+"\n\n"+c["usage"].toString()+"\n\n"+c["family"].toString());}}
 else {
  QJsonObject command;for(const auto &v:commands)if(v.toObject()["name"]==committed[0])command=v.toObject();
  const QString overview=command["summary"].toString()+"\n\n"+command["usage"].toString();QString kind;int position=0;QString pending;
  const auto options=command["options"].toArray();
  for(int i=1;i<committed.size();++i){if(!pending.isEmpty()){pending.clear();continue;}bool option=false;for(const auto &o:options){const auto object=o.toObject();const auto token=object["token"].toString();if(token==committed[i]){pending=object["kind"].toString();option=true;break;}if(token.endsWith('=') && committed[i].startsWith(token)){option=true;break;}}if(!option && !committed[i].startsWith('-'))++position;}
  for(const auto &v:options){const auto o=v.toObject();const auto token=o["token"].toString();if(token.endsWith('=') && partial.startsWith(token)){valuePrefix=token;partial=partial.mid(token.size());pending=o["kind"].toString();break;}}
  kind=pending;
  if(kind.isEmpty() && position==0 && command["family"]=="cpmtools" && !committed.contains("-f") && partial.isEmpty())add("-f",overview+"\n\nChoose the CP/M disk definition next.");
  if(kind.isEmpty()){auto roles=command["positionals"].toArray();if(position<roles.size())kind=roles[position].toString();}
  if(pending=="format"){
   if(!context.format.isEmpty()){QString detail;for(const auto &v:context.formats)if(v.toObject()["id"]==context.format)detail=v.toObject()["description"].toString();add(context.format,overview+"\n\nCurrent image format (default): "+context.format+"\n"+detail);}
   for(const auto &v:context.formats){auto f=v.toObject();const auto id=f["id"].toString(f["name"].toString());if(id!=context.format)add(id,overview+"\n\n"+id+"\n"+f["description"].toString());}
  }else if(kind=="driver" || kind=="lib-format"){for(const auto &v:kind=="driver"?drivers:libFormats){const auto row=v.toObject();add(row["id"].toString(),overview+"\n\n"+row["description"].toString()+(kind=="lib-format"?"\nLibDsk geometry identifiers are separate from CP/M diskdefs. Run dskid --formats to list runtime additions.":""));}}
  else if(kind=="image" || kind=="path"){
   if(kind=="image" && !context.image.isEmpty())add(quote(context.image),overview+"\n\nSaved source image (default): "+context.image+(context.dirty?"\nUnsaved Workbench edits are not included.":""));
   QString prefix=partial;if(prefix.startsWith('"') || prefix.startsWith('\''))prefix.remove(0,1);const QFileInfo info(QDir(directory->text()),prefix);const QString parentPath=prefix.isEmpty()?directory->text():info.absolutePath();QDir folder(parentPath);
   const auto entries=folder.entryInfoList(QDir::AllEntries|QDir::NoDotAndDotDot|QDir::Hidden,QDir::DirsFirst|QDir::Name);int count=0;
   for(const auto &entry:entries){QString candidate=prefix.contains('/') || prefix.contains('\\')?entry.absoluteFilePath():entry.fileName();if(entry.isDir())candidate+='/';if(candidate==context.image || !candidate.startsWith(prefix,Qt::CaseInsensitive))continue;if(count++>2000)break;add(quote(candidate),overview+"\n\n"+(entry.isDir()?"Directory: ":"File: ")+entry.absoluteFilePath());}
  }else if(kind=="cpm-file"){for(const auto &v:context.files){const QString name=v.toObject()["name"].toString();if(name.size()>2)add(name.left(2).toInt()==0?"0:"+name.mid(2):QString::number(name.left(2).toInt())+":"+name.mid(2),overview+"\n\nFilename from the image context: "+name+"\nSource listing may differ if there are unsaved edits.");}}
  else if(kind=="attributes")for(const auto &a:{"r","s","a","n","1","2","3","4"})add(a,overview+"\n\nAttribute string: r read-only, s system, a archive, 1–4 user flags, n reset, m unset following flags.");
  if(pending.isEmpty())for(const auto &v:options){const auto o=v.toObject();if(!committed.contains(o["token"].toString()))add(o["token"].toString(),overview+"\n\n"+o["token"].toString()+" — "+o["help"].toString());}
  if(choices.isEmpty())help->setPlainText(overview+"\n\nNext argument: "+kind+"\nType its value, or edit the command. Values are passed literally, without shell expansion.");
 }
 if(!choices.isEmpty()){suggestions->setCurrentRow(0);selectSuggestion(0);}else{line->setProperty("completion",QString());line->update();}
}
void CommandConsole::acceptSuggestion(){int row=suggestions->currentRow();if(row<0 || row>=choices.size())return;QString result=choices[row].first;
 // Accepting a cpmtools command advances to its format switch in one keystroke.
 if(words(line->text()).size()<=1 && !line->text().endsWith(' '))for(const auto &v:commands){auto c=v.toObject();if(c["name"]==result && c["family"]=="cpmtools")result+=" -f";}
 const auto accepted=words(result);const bool directoryToken=!accepted.isEmpty() && accepted.last().endsWith('/');line->setText(result.endsWith('=') || directoryToken?result:result+' ');line->setCursorPosition(line->text().size());dismissed=false;refresh();}
void CommandConsole::history(int direction){if(historyLines.isEmpty())return;if(historyIndex==historyLines.size())historyDraft=line->text();historyIndex=qBound(0,historyIndex+direction,int(historyLines.size()));line->setText(historyIndex==historyLines.size()?historyDraft:historyLines[historyIndex]);line->setCursorPosition(line->text().size());dismissed=false;refresh();}
bool CommandConsole::eventFilter(QObject *object,QEvent *event){if(event->type()==QEvent::KeyPress){auto *key=static_cast<QKeyEvent *>(event);if(object==line || object==suggestions){if(object==line && line->composing)return QDialog::eventFilter(object,event);if(key->key()==Qt::Key_Escape){dismissed=true;refresh();return true;}if(key->key()==Qt::Key_Up || key->key()==Qt::Key_Down){const int d=key->key()==Qt::Key_Up?-1:1;if(key->modifiers()&Qt::ControlModifier)history(d);else if(suggestions->count())suggestions->setCurrentRow((suggestions->currentRow()+d+suggestions->count())%suggestions->count());return true;}if(key->key()==Qt::Key_Right && (key->modifiers()==Qt::NoModifier || key->modifiers()==Qt::KeypadModifier) && (object==suggestions || line->cursorPosition()==line->text().size())){acceptSuggestion();return true;}if(key->key()==Qt::Key_Return || key->key()==Qt::Key_Enter){execute();return true;}}}return QDialog::eventFilter(object,event);}
void CommandConsole::execute(){
 if(!runButton->isEnabled())return;
 if(process.state()!=QProcess::NotRunning){process.write(line->text().toUtf8()+'\n');append(line->text()+'\n');line->clear();return;}
 bool complete=false;auto args=words(line->text(),&complete);if(args.isEmpty())return;if(!complete){state->setText("Close the quoted argument before running.");return;}
 QJsonObject command;for(const auto &v:commands)if(v.toObject()["name"]==args[0])command=v.toObject();
 if(command.isEmpty()){state->setText("Choose one of the bundled commands. Shell commands are not supported.");return;}
 if(!QDir(directory->text()).exists()){state->setText("Choose an existing working directory.");return;}
 bool confirmed=false;const QString name=args.takeFirst();bool writes=command["may_write"].toBool() && !(name=="fsck.cpm" && args.contains("-n"));
 if(args==QStringList{"--help"} || args==QStringList{"-h"} || args==QStringList{"-?"} || args==QStringList{"--version"} || args==QStringList{"--formats"} || args==QStringList{"--types"})writes=false;
 if(writes){confirmed=QMessageBox::question(this,"Run modifying command?","This utility can write files directly, outside Workbench's Save/Discard workflow. Open image tabs are protected.\n\n"+line->text(),QMessageBox::Cancel|QMessageBox::Yes,QMessageBox::Cancel)==QMessageBox::Yes;if(!confirmed)return;}
 QString definitions=context.catalogue;if(definitions.isEmpty())definitions=QDir(paths.root).filePath("fixtures/diskdefs");
 QJsonObject spec{{"command",name},{"arguments",QJsonArray::fromStringList(args)},{"cwd",QFileInfo(directory->text()).absoluteFilePath()},{"utilities",QCoreApplication::applicationDirPath()},{"diskdefs",definitions},{"helper",paths.helper},{"confirmed",confirmed},{"protected",QJsonArray::fromStringList(protectedImages?protectedImages():QStringList{})}};
 // Tests/development builds may supply the packaged sibling utilities explicitly.
 const auto utilities=property("utilitiesDirectory").toString();if(!utilities.isEmpty())spec["utilities"]=utilities;
 cancelled=false;launch=QJsonDocument(spec).toJson(QJsonDocument::Compact)+'\n';
 historyLines.removeAll(line->text());historyLines.append(line->text());while(historyLines.size()>200)historyLines.removeFirst();historyIndex=historyLines.size();settings->setValue("console/history",historyLines);
 append("\n"+directory->text()+" > "+line->text()+"\n");line->clear();decoder=QStringDecoder(QStringDecoder::Utf8);
 directory->setEnabled(false);runButton->setText("Send input");stopButton->setEnabled(true);state->setText("Running "+name+"…");
 process.setWorkingDirectory(directory->text());process.start(paths.python,{"-I","-B","-u",QDir(paths.root).filePath("prototype/command_console.py")});refresh();line->setFocus();
}
bool CommandConsole::contain(){
#ifdef Q_OS_WIN
 HANDLE handle=CreateJobObjectW(nullptr,nullptr);if(!handle)return false;JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
 HANDLE child=OpenProcess(PROCESS_SET_QUOTA|PROCESS_TERMINATE,FALSE,DWORD(process.processId()));const bool ok=child && SetInformationJobObject(handle,JobObjectExtendedLimitInformation,&limits,sizeof(limits)) && AssignProcessToJobObject(handle,child);if(child)CloseHandle(child);if(!ok){CloseHandle(handle);return false;}job=handle;
#endif
 return true;
}
void CommandConsole::cancel(){cancelled=true;launch.clear();if(process.state()==QProcess::NotRunning)return;
#ifdef Q_OS_WIN
 if(job)TerminateJobObject(static_cast<HANDLE>(job),1);
#else
 if(process.processId()>0)::kill(-pid_t(process.processId()),SIGKILL);
#endif
 process.kill();state->setText("Cancelling command…");
}
void CommandConsole::finished(int code,QProcess::ExitStatus status){append(decoder.decode(process.readAllStandardOutput()));append(QString("\n[%1 %2]\n").arg(status==QProcess::NormalExit?"Exit status":"Command stopped; status").arg(code));
#ifdef Q_OS_WIN
 if(job){CloseHandle(static_cast<HANDLE>(job));job=nullptr;}
#endif
 directory->setEnabled(true);runButton->setText("Run");stopButton->setEnabled(false);state->setText(cancelled?"Cancelled. Any writes already performed by the utility remain on disk.":status==QProcess::NormalExit && code==0?"Finished":"Command did not finish successfully; see output above.");dismissed=false;refresh();}
void CommandConsole::closeEvent(QCloseEvent *event){if(process.state()!=QProcess::NotRunning){if(QMessageBox::question(this,"Command running","Cancel the running command and close the console?",QMessageBox::Cancel|QMessageBox::Yes,QMessageBox::Cancel)!=QMessageBox::Yes){event->ignore();return;}cancel();}event->accept();}

void CommandConsole::keyPressEvent(QKeyEvent *event){if(event->key()==Qt::Key_Escape){dismissed=true;refresh();event->accept();return;}QDialog::keyPressEvent(event);}
