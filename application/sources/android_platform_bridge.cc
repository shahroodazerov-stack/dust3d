#include "android_platform_bridge.h"
#include <QDir>
#include <QFile>
#include <QFileDialog>
#include <QFileInfo>
#include <QStandardPaths>
#include <QUrl>
#include <QUuid>
#if defined(Q_OS_ANDROID)
#include <QCoreApplication>
#include <QJniEnvironment>
#include <QJniObject>
#include <QtCore/qcoreapplication_platform.h>
#endif

namespace AndroidPlatformBridge {

bool isAndroid()
{
#if defined(Q_OS_ANDROID)
    return true;
#else
    return false;
#endif
}

bool isContentUri(const QString& pathOrUri)
{
    return pathOrUri.startsWith(QStringLiteral("content://"), Qt::CaseInsensitive);
}

QString openFile(QWidget* parent, const QString& caption, const QString& filter, bool showAllFilesOnAndroid)
{
#if defined(Q_OS_ANDROID)
    // Android's DocumentsUI filters by MIME type. Custom extensions such as .ds3 have no
    // reliable MIME type, so for those let the picker show every file.
    const QString pickerFilter = showAllFilesOnAndroid ? QStringLiteral("All Files (*)") : filter;
    return QFileDialog::getOpenFileName(parent, caption, QString(), pickerFilter);
#else
    Q_UNUSED(showAllFilesOnAndroid);
    return QFileDialog::getOpenFileName(parent, caption, QString(), filter);
#endif
}

QString saveFile(QWidget* parent, const QString& caption, const QString& suggestedFileName, const QString& filter)
{
#if defined(Q_OS_ANDROID)
    // Pass the full suggested name with its extension. An empty filter keeps the SAF
    // helper on */* so Android does not force a different extension on the document.
    Q_UNUSED(filter);
    const QString initialPath = QDir(appDataDirectory()).filePath(suggestedFileName);
    return QFileDialog::getSaveFileName(parent, caption, initialPath, QString());
#else
    return QFileDialog::getSaveFileName(parent, caption, suggestedFileName, filter);
#endif
}

QString selectDirectory(QWidget* parent, const QString& caption)
{
    return QFileDialog::getExistingDirectory(parent, caption);
}

QString displayName(const QString& pathOrUri)
{
    if (isContentUri(pathOrUri)) {
        QFileInfo info(pathOrUri);
        const QString name = info.fileName();
        if (!name.isEmpty())
            return name;
        const int separator = pathOrUri.lastIndexOf('/');
        const QString lastSegment = separator >= 0 ? pathOrUri.mid(separator + 1) : pathOrUri;
        return QUrl::fromPercentEncoding(lastSegment.toUtf8());
    }
    return QFileInfo(pathOrUri).fileName();
}

QString completeBaseName(const QString& pathOrUri)
{
    const QString name = displayName(pathOrUri);
    if (name.isEmpty())
        return QString();
    return QFileInfo(name).completeBaseName();
}

QByteArray readFile(const QString& pathOrUri, bool* ok)
{
    if (ok)
        *ok = false;
    QFile file(pathOrUri);
    if (!file.open(QIODevice::ReadOnly))
        return QByteArray();
    const QByteArray data = file.readAll();
    if (ok)
        *ok = true;
    return data;
}

bool writeFile(const QString& pathOrUri, const QByteArray& data)
{
    QFile file(pathOrUri);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate))
        return false;
    const qint64 written = file.write(data);
    const bool flushed = file.flush();
    file.close();
    return written == static_cast<qint64>(data.size()) && flushed && file.error() == QFileDevice::NoError;
}

bool copyLocalFileToPath(const QString& localSourcePath, const QString& targetPathOrUri)
{
    bool ok = false;
    const QByteArray data = readFile(localSourcePath, &ok);
    if (!ok)
        return false;
    return writeFile(targetPathOrUri, data);
}

bool loadImage(const QString& pathOrUri, QImage* image)
{
    if (!image)
        return false;
    bool ok = false;
    const QByteArray data = readFile(pathOrUri, &ok);
    if (!ok)
        return false;
    return image->loadFromData(data);
}

bool copyDirectoryContentsToPath(const QString& localDirectory, const QString& targetDirectoryOrUri, QString* errorMessage)
{
    QDir directory(localDirectory);
    const QFileInfoList files = directory.entryInfoList(QDir::Files | QDir::NoDotAndDotDot, QDir::Name);
    QStringList failedFiles;
    for (const QFileInfo& fileInfo : files) {
        const QString target = targetDirectoryOrUri + QStringLiteral("/") + fileInfo.fileName();
        if (!copyLocalFileToPath(fileInfo.absoluteFilePath(), target))
            failedFiles.append(fileInfo.fileName());
    }
    if (!failedFiles.isEmpty()) {
        if (errorMessage)
            *errorMessage = failedFiles.join(QStringLiteral(", "));
        return false;
    }
    return true;
}

void requestPersistableWriteAccess(const QString& pathOrUri)
{
#if defined(Q_OS_ANDROID)
    if (!isContentUri(pathOrUri))
        return;
    QJniObject context = QNativeInterface::QAndroidApplication::context();
    if (!context.isValid())
        return;
    QJniObject resolver = context.callObjectMethod("getContentResolver", "()Landroid/content/ContentResolver;");
    if (!resolver.isValid())
        return;
    const QJniObject uriString = QJniObject::fromString(pathOrUri);
    QJniObject uri = QJniObject::callStaticObjectMethod("android/net/Uri", "parse",
        "(Ljava/lang/String;)Landroid/net/Uri;", uriString.object<jstring>());
    if (!uri.isValid())
        return;
    const jint readFlag = QJniObject::getStaticField<jint>("android/content/Intent", "FLAG_GRANT_READ_URI_PERMISSION");
    const jint writeFlag = QJniObject::getStaticField<jint>("android/content/Intent", "FLAG_GRANT_WRITE_URI_PERMISSION");
    resolver.callMethod<void>("takePersistableUriPermission", "(Landroid/net/Uri;I)V", uri.object(), readFlag | writeFlag);
    QJniEnvironment environment;
    environment.checkAndClearExceptions(QJniEnvironment::OutputMode::Silent);
#else
    Q_UNUSED(pathOrUri);
#endif
}

QString appDataDirectory()
{
    QString directory = QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
    if (directory.isEmpty())
        directory = QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
    if (directory.isEmpty())
        directory = QDir::homePath();
    QDir().mkpath(directory);
    return directory;
}

QString cacheDirectory()
{
    QString directory = QStandardPaths::writableLocation(QStandardPaths::CacheLocation);
    if (directory.isEmpty())
        directory = QStandardPaths::writableLocation(QStandardPaths::TempLocation);
    if (directory.isEmpty())
        directory = QDir(appDataDirectory()).filePath(QStringLiteral("cache"));
    QDir().mkpath(directory);
    return directory;
}

QString createTempDirectory(const QString& prefix)
{
    const QString directory = QDir(cacheDirectory()).filePath(prefix + QStringLiteral("-") + QUuid::createUuid().toString(QUuid::WithoutBraces));
    if (!QDir().mkpath(directory))
        return QString();
    return directory;
}

void removeTempDirectory(const QString& localDirectory)
{
    if (localDirectory.isEmpty() || isContentUri(localDirectory))
        return;
    QDir directory(localDirectory);
    directory.removeRecursively();
}

} // namespace AndroidPlatformBridge
