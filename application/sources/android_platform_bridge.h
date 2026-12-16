#ifndef DUST3D_APPLICATION_ANDROID_PLATFORM_BRIDGE_H_
#define DUST3D_APPLICATION_ANDROID_PLATFORM_BRIDGE_H_

#include <QByteArray>
#include <QImage>
#include <QString>
#include <QWidget>

// File and storage helpers that keep the desktop document and export flows working on
// Android. On Android the Qt platform file dialog opens the system Storage Access
// Framework picker and returns content:// URIs. Qt's Android content file engine lets
// QFile/QDir/QFileInfo operate on those URIs directly. Desktop platforms keep using
// regular local paths and dialogs.
namespace AndroidPlatformBridge {

bool isAndroid();
bool isContentUri(const QString& pathOrUri);

// Native file/directory dialogs. On Android the returned string is a content:// URI
// (or empty when the dialog is cancelled). showAllFilesOnAndroid makes the Android
// picker list every file, which is needed for custom extensions (.ds3, .glb) that
// Android cannot map to a MIME type reliably.
QString openFile(QWidget* parent, const QString& caption, const QString& filter, bool showAllFilesOnAndroid = false);
QString saveFile(QWidget* parent, const QString& caption, const QString& suggestedFileName, const QString& filter);
QString selectDirectory(QWidget* parent, const QString& caption);

// Name helpers that understand both local paths and content:// URIs.
QString displayName(const QString& pathOrUri);
QString completeBaseName(const QString& pathOrUri);

// Content helpers that work for local paths and content:// URIs.
QByteArray readFile(const QString& pathOrUri, bool* ok = nullptr);
bool writeFile(const QString& pathOrUri, const QByteArray& data);
bool copyLocalFileToPath(const QString& localSourcePath, const QString& targetPathOrUri);
bool loadImage(const QString& pathOrUri, QImage* image);
bool copyDirectoryContentsToPath(const QString& localDirectory, const QString& targetDirectoryOrUri, QString* errorMessage = nullptr);

// Best-effort request to keep read/write access to a SAF document or tree URI across
// app restarts (DocumentsUI grants persistable permissions for picker results).
void requestPersistableWriteAccess(const QString& pathOrUri);

// App-private writable directories for staging exports and temporary files.
QString appDataDirectory();
QString cacheDirectory();
QString createTempDirectory(const QString& prefix);
void removeTempDirectory(const QString& localDirectory);

} // namespace AndroidPlatformBridge

#endif
