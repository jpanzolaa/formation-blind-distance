// Graba la ventana de Qtenv: se precarga en el proceso, pulsa "Run" y guarda la ventana real
// cada GRAB_MS desde el instante simulado GRAB_FROM (s). No toca la simulación.
// Variables: GRAB_DIR, GRAB_MS, GRAB_N, GRAB_FROM, GRAB_ACTION.
#include <QAction>
#include <QApplication>
#include <QDir>
#include <QGraphicsView>
#include <QMainWindow>
#include <QSplitter>
#include <QTimer>
#include <cstdio>
#include <cstdlib>
#include <omnetpp.h>

static int env(const char *n, int d) { const char *v = getenv(n); return v ? atoi(v) : d; }

static QMainWindow *window()
{
    for (QWidget *w : QApplication::topLevelWidgets())
        if (auto *m = qobject_cast<QMainWindow *>(w))
            if (m->isVisible())
                return m;
    return nullptr;
}

static bool trigger(QMainWindow *m, const char *name)
{
    for (QAction *a : m->findChildren<QAction *>())
        if (a->objectName() == name || a->text().remove('&') == name) { a->trigger(); return true; }
    fprintf(stderr, "grab: no existe %s\n", name);
    return false;
}

static void start()
{
    static int ticks = 0, shots = 0, running = 0;
    auto *t = new QTimer(qApp);
    QObject::connect(t, &QTimer::timeout, [t] {
        QMainWindow *m = window();
        if (!m) return;
        ++ticks;
        if (ticks == 1) m->resize(1600, 900);
        if (ticks == 5)  // más sitio para la red que para el registro
            for (QSplitter *s : m->findChildren<QSplitter *>())
                if (s->objectName() != "mainSplitter" && s->orientation() == Qt::Vertical && s->count() == 2 && s->width() > 800 && s->widget(0)->findChild<QGraphicsView *>())
                    s->setSizes({env("GRAB_CANVAS", 610), 130});
        if (ticks < 10) return;
        double now = omnetpp::cSimulation::getActiveSimulation()->getSimTime().dbl();
        if (running == 0) {  // avance rápido hasta el instante pedido
            running = 1;
            QTimer::singleShot(0, m, [m] { trigger(m, "actionExpressRun"); });
        }
        else if (running == 1 && now >= env("GRAB_FROM", 4)) {
            running = 2;
            trigger(m, "actionStop");
        }
        else if (running >= 2 && running < 6) {
            if (++running == 6)
                QTimer::singleShot(0, m, [m] { trigger(m, getenv("GRAB_ACTION") ? getenv("GRAB_ACTION") : "actionRun"); });
        }
        else if (running == 6) {
            fprintf(stderr, "imagen,%d,%.9f\n", shots, now);  // instante simulado de cada imagen
            m->grab().save(QString("%1/q_%2.jpg").arg(getenv("GRAB_DIR")).arg(shots++, 5, 10, QChar('0')), "JPG", 93);
            if (shots >= env("GRAB_N", 50)) {
                fflush(nullptr);
                _Exit(0);
            }
        }
    });
    t->start(env("GRAB_MS", 80));
}
Q_COREAPP_STARTUP_FUNCTION(start)
