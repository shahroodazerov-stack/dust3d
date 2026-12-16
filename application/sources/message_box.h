#ifndef MESSAGE_BOX_H
#define MESSAGE_BOX_H

#include <QAbstractButton>
#include <QEventLoop>
#include <QFont>
#include <QFrame>
#include <QHBoxLayout>
#include <QKeyEvent>
#include <QLabel>
#include <QList>
#include <QMessageBox>
#include <QObject>
#include <QPair>
#include <QPushButton>
#include <QString>
#include <QVBoxLayout>
#include <QWidget>

// On Android a QMessageBox created as its own window (the default for
// QMessageBox::exec()) is painted above the application window, but touch
// events keep going to the window underneath (Qt lowers styled dialog windows
// in the Android window stack), so the buttons cannot be tapped. Instead,
// show an in-window overlay (dim scrim + centered panel) and run a local event
// loop; touch then follows the normal widget hit test.
namespace MessageBox {

#if defined(Q_OS_ANDROID)
class Overlay : public QWidget {
public:
    Overlay(QWidget* host, const QString& title, const QString& text,
        QMessageBox::StandardButtons buttons, QMessageBox::StandardButton defaultButton)
        : QWidget(host)
        , m_buttons(buttons)
    {
        setObjectName(QStringLiteral("messageBoxOverlay"));
        setAttribute(Qt::WA_StyledBackground, true);
        setStyleSheet(QStringLiteral("#messageBoxOverlay { background-color: rgba(0, 0, 0, 140); }"));
        setGeometry(host->rect());

        QVBoxLayout* outerLayout = new QVBoxLayout(this);
        outerLayout->setContentsMargins(16, 16, 16, 16);
        outerLayout->addStretch(1);

        QHBoxLayout* centerLayout = new QHBoxLayout;
        centerLayout->addStretch(1);

        QFrame* panel = new QFrame(this);
        panel->setObjectName(QStringLiteral("messageBoxPanel"));
        panel->setStyleSheet(QStringLiteral(
            "#messageBoxPanel { background-color: #2b2b2b; border: 1px solid #555555; border-radius: 6px; }"));
        panel->setMinimumWidth(qMin(300, qMax(200, host->width() - 32)));
        panel->setMaximumWidth(qMax(200, host->width() - 32));
        centerLayout->addWidget(panel);
        centerLayout->addStretch(1);
        outerLayout->addLayout(centerLayout);
        outerLayout->addStretch(1);

        QVBoxLayout* panelLayout = new QVBoxLayout(panel);
        panelLayout->setContentsMargins(16, 14, 16, 14);
        panelLayout->setSpacing(10);

        if (!title.isEmpty()) {
            QLabel* titleLabel = new QLabel(title, panel);
            QFont titleFont = titleLabel->font();
            titleFont.setBold(true);
            titleLabel->setFont(titleFont);
            titleLabel->setStyleSheet(QStringLiteral("color: #ffffff; background: transparent;"));
            panelLayout->addWidget(titleLabel);
        }

        QLabel* textLabel = new QLabel(text, panel);
        textLabel->setWordWrap(true);
        textLabel->setStyleSheet(QStringLiteral("color: #f0f0f0; background: transparent;"));
        panelLayout->addWidget(textLabel);

        QHBoxLayout* buttonLayout = new QHBoxLayout;
        buttonLayout->addStretch(1);
        const QList<QPair<QMessageBox::StandardButton, QString>> buttonDefs = {
            { QMessageBox::Yes, tr("Yes") },
            { QMessageBox::No, tr("No") },
            { QMessageBox::Ok, tr("OK") },
            { QMessageBox::Cancel, tr("Cancel") },
        };
        for (const auto& def : buttonDefs) {
            if (!(buttons & def.first))
                continue;
            QPushButton* button = new QPushButton(def.second, panel);
            button->setMinimumSize(88, 44);
            button->setFocusPolicy(Qt::StrongFocus);
            button->installEventFilter(this);
            if (def.first == defaultButton
                || (defaultButton == QMessageBox::NoButton && m_default == QMessageBox::NoButton)) {
                m_default = def.first;
                m_defaultWidget = button;
            }
            QMessageBox::StandardButton resultButton = def.first;
            connect(button, &QPushButton::clicked, this, [this, resultButton]() {
                m_result = resultButton;
                m_loop.quit();
            });
            buttonLayout->addWidget(button);
        }
        panelLayout->addLayout(buttonLayout);

        if (m_defaultWidget) {
            m_defaultWidget->setDefault(true);
            m_defaultWidget->setFocus();
        }
    }

    QMessageBox::StandardButton run()
    {
        show();
        raise();
        setFocus();
        m_loop.exec();
        hide();
        return m_result;
    }

protected:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (event->type() == QEvent::KeyPress) {
            QKeyEvent* keyEvent = static_cast<QKeyEvent*>(event);
            if (keyEvent->key() == Qt::Key_Back || keyEvent->key() == Qt::Key_Escape) {
                m_result = negativeButton();
                m_loop.quit();
                return true;
            }
        }
        return QWidget::eventFilter(watched, event);
    }

    void keyPressEvent(QKeyEvent* event) override
    {
        if (event->key() == Qt::Key_Back || event->key() == Qt::Key_Escape) {
            m_result = negativeButton();
            m_loop.quit();
            return;
        }
        QWidget::keyPressEvent(event);
    }

private:
    QMessageBox::StandardButton negativeButton() const
    {
        if (m_buttons & QMessageBox::No)
            return QMessageBox::No;
        if (m_buttons & QMessageBox::Cancel)
            return QMessageBox::Cancel;
        if (m_buttons & QMessageBox::Ok)
            return QMessageBox::Ok;
        return m_default;
    }

    QMessageBox::StandardButtons m_buttons = QMessageBox::NoButton;
    QMessageBox::StandardButton m_default = QMessageBox::NoButton;
    QMessageBox::StandardButton m_result = QMessageBox::NoButton;
    QEventLoop m_loop;
    QPushButton* m_defaultWidget = nullptr;
};
#endif

inline QMessageBox::StandardButton exec(QMessageBox& box, QWidget* parent)
{
#if defined(Q_OS_ANDROID)
    QWidget* host = parent ? parent->window() : nullptr;
    if (host) {
        Overlay overlay(host, box.windowTitle(), box.text(), box.standardButtons(),
            box.standardButton(box.defaultButton()));
        return overlay.run();
    }
#else
    Q_UNUSED(parent);
#endif
    return static_cast<QMessageBox::StandardButton>(box.exec());
}

inline QMessageBox::StandardButton question(QWidget* parent,
    const QString& title,
    const QString& text,
    QMessageBox::StandardButtons buttons = QMessageBox::Yes | QMessageBox::No,
    QMessageBox::StandardButton defaultButton = QMessageBox::NoButton)
{
    QMessageBox box(QMessageBox::Question, title, text, buttons, parent);
    if (defaultButton != QMessageBox::NoButton)
        box.setDefaultButton(defaultButton);
    return exec(box, parent);
}

inline QMessageBox::StandardButton warning(QWidget* parent,
    const QString& title,
    const QString& text,
    QMessageBox::StandardButtons buttons = QMessageBox::Ok,
    QMessageBox::StandardButton defaultButton = QMessageBox::NoButton)
{
    QMessageBox box(QMessageBox::Warning, title, text, buttons, parent);
    if (defaultButton != QMessageBox::NoButton)
        box.setDefaultButton(defaultButton);
    return exec(box, parent);
}

}

#endif
