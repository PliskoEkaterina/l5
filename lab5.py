from pathlib import Path #чтобы программе было удобно обращаться к папкам и файлам
from parser import parse #parse читает JSON-файл с описанием электрической схемы
from solver import DommelSolver #подключает из моего файла solver.py класс DommelSolver, главный "вычислитель" схемы
import numpy
import matplotlib.pyplot as plt #библиотека matplotlib, именно её модуль pyplot, который отвечает за рисование графиков
import threading # для создания потоков, многопоточность
import multiprocessing
import time #модуль Python для работы со временем

# Функция запускает расчёт схемы
def run(cfg_path: str, n_steps: int): # путь к файлу со схемой, количество шагов расчёта
    A, Y, E, J, components, dt = parse(cfg_path) #вызываем функцию из parser.py, которая читает JSON
    solver = DommelSolver(A, Y, E, J, components, dt) #cоздаётся объект-решатель solver класса DommelSolver
    times = []
    currents = []
    U0s = []
    for k in range(n_steps):
        U0, I = solver.step() #вычисляет новые токи и напряжения через один промежуток времени dt
        times.append(solver.get_time()) #float
        currents.append(I.copy()) #массив
        U0s.append(U0.flatten().copy()) #.flatten() превращает её в одномерный плоский список.
    return numpy.array(times), numpy.array(currents), numpy.array(U0s), dt #превращает списки в специальный массив из библиотеки NumPy, шаг времени

# Последовательный (однопоточный) расчёт нескольких схем
def run_onethread(configs: list, n_steps: int): #список, в котором перечислены все схемы для расчёта
    results = {} #результаты расчёта каждой схемы
    for name, path in configs: #Для каждой схемы из списка возьми её имя и путь
        results[name] = run(path, n_steps) #вызывается функция run, делает полный расчёт этой схемы и возвращает четыре объекта
    return results

# Многопоточный запуск
# Задача одного потока
def thread_worker(name, cfg_path, n_steps, results, lock): # имя схемы,путь к JSON-файлу схемы...блокировка
    result = run(cfg_path, n_steps) #вызывается функция run, которая полностью рассчитывает одну электрическую схему
    with lock:
        results[name] = result

def run_threading(configs, n_steps):
    results = {}
    lock = threading.Lock() #создаёт объект блокировки, Lock — это класс
    threads = [] # складывать все созданные потоки
    for name, path in configs:
        t = threading.Thread(target=thread_worker,
                             args=(name, path, n_steps, results, lock))  #вызываем конструктор класса Thread из модуля threading, чтобы создать новый поток
        threads.append(t) #добавляем созданный поток t в список threads
    for t in threads:
        t.start() # Запускает поток. Поток начинает выполнять свою задачу параллельно с другими потоками и с главной программой
    for t in threads:
        t.join() # останавливает главную программу и ждёт, пока конкретный поток t полностью завершит свою работу
    return results

# Многопроцессорный запуск
def multiprocessing_worker(name, cfg_path, n_steps, result_queue):
    result_queue.put((name, run(cfg_path, n_steps))) #создаётся кортеж из двух элементов: первое — имя схемы, второе — результат расчёта

def run_multiprocessing(configs, n_steps):
    result_queue = multiprocessing.Queue() #создаёт очередь. Это специальный объект, через который разные процессы могут безопасно обмениваться данными
    processes = [] # складываем все созданные процессы
    for name, path in configs:
        p = multiprocessing.Process(target=multiprocessing_worker,
                                    args=(name, path, n_steps, result_queue))
        processes.append(p)
    for p in processes:
        p.start()
    results = {}
    for _ in configs: # не важен номер итерации, главное — повторить нужное количество раз
        name, result = result_queue.get() # команда забрать один элемент из очереди, кортеж из двух частей
        results[name] = result
    for p in processes:
        p.join()
    return results

# ====================== Построение графиков ======================
def plot_rl(results: dict, out_dir: Path):
    t, I, U0, dt = results["rl.json"]
    R, L, V = 100, 0.01, 10
    tau = L / R
    I_ana = (V / R) * (1 - numpy.exp(-t / tau))
    U_R_ana = I_ana * R
    U_L_ana = V * numpy.exp(-t / tau)
    U_R_sim = U0[:, 0] - U0[:, 1]
    U_L_sim = U0[:, 1]
    I_sim = I[:, 0]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7))
    fig.suptitle("RL_series: R=100 Ом, L=0.01 Гн, V=10 В", fontsize=13)
    ax1.set_title("Напряжения (ветви 1 - R, 2 - L)")
    ax1.plot(t * 1e3, U_R_sim, label="U_R(Доммель)", color="blue")
    ax1.plot(t * 1e3, U_R_ana, "--", label="U_R(аналит)", color="blue", alpha=0.5)
    ax1.plot(t * 1e3, U_L_sim, label="U_L(Доммель)", color="red")
    ax1.plot(t * 1e3, U_L_ana, "--", label="U_L(аналит)", color="red", alpha=0.5)
    ax1.set_xlabel("t, мс")
    ax1.set_ylabel("U, В")
    ax1.legend()
    ax1.grid(True)

    ax2.set_title("Ток")
    ax2.plot(t * 1e3, I_sim, label="I(Доммель)", color="green")
    ax2.plot(t * 1e3, I_ana, "--", label="I(аналит)", color="green", alpha=0.5)
    ax2.set_xlabel("t, мс")
    ax2.set_ylabel("I, А")
    ax2.legend()
    ax2.grid(True)

    plt.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_dir / "rl_series.png", dpi=120)
    plt.close()

def plot_rc(results: dict, out_dir: Path):
    t, I, U0, dt = results["rc.json"]
    R, C, V = 1000, 0.00001, 10
    tau = R * C
    I_ana = (V / R) * numpy.exp(-t / tau)
    U_R_ana = I_ana * R
    U_C_ana = V * (1 - numpy.exp(-t / tau))
    U_R_sim = U0[:, 0] - U0[:, 1]
    U_C_sim = U0[:, 1]
    I_sim = I[:, 0]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7))
    fig.suptitle("RC_series: R=1000 Ом, C=10 мкФ, V=10 В", fontsize=13)
    ax1.set_title("Напряжения (ветви 1 - R, 2 - C)")
    ax1.plot(t * 1e3, U_R_sim, label="U_R(Доммель)", color="blue")
    ax1.plot(t * 1e3, U_R_ana, "--", label="U_R(аналит)", color="blue", alpha=0.5)
    ax1.plot(t * 1e3, U_C_sim, label="U_C(Доммель)", color="red")
    ax1.plot(t * 1e3, U_C_ana, "--", label="U_C(аналит)", color="red", alpha=0.5)
    ax1.set_xlabel("t, мс")
    ax1.set_ylabel("U, В")
    ax1.legend()
    ax1.grid(True)

    ax2.set_title("Ток")
    ax2.plot(t * 1e3, I_sim, label="I(Доммель)", color="green")
    ax2.plot(t * 1e3, I_ana, "--", label="I(аналит)", color="green", alpha=0.5)
    ax2.set_xlabel("t, мс")
    ax2.set_ylabel("I, А")
    ax2.legend()
    ax2.grid(True)

    plt.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_dir / "rc_series.png", dpi=120)
    plt.close()

def plot_rlc(results: dict, out_dir: Path):
    t, I, U0, dt = results["rlc_series.json"]
    R, L, C, V = 10, 0.01, 0.0001, 10
    alpha = R / (2 * L)
    omega0 = 1 / numpy.sqrt(L * C)
    disc = alpha**2 - omega0**2

    if disc < 0:          # колебательный режим
        wd = numpy.sqrt(-disc)
        I_ana = (V / (L * wd)) * numpy.exp(-alpha * t) * numpy.sin(wd * t)
        U_C_ana = V * (1 - numpy.exp(-alpha * t) * (numpy.cos(wd * t) + (alpha / wd) * numpy.sin(wd * t)))
    elif disc == 0:        # критический режим
        I_ana = (V / L) * t * numpy.exp(-alpha * t)
        U_C_ana = V * (1 - (1 + alpha * t) * numpy.exp(-alpha * t))
    else:                  # апериодический режим
        s1 = -alpha + numpy.sqrt(disc)
        s2 = -alpha - numpy.sqrt(disc)
        A1 = V / (L * (s1 - s2))
        A2 = -V / (L * (s1 - s2))
        I_ana = A1 * numpy.exp(s1 * t) + A2 * numpy.exp(s2 * t)
        U_C_ana = V + (A1 / (C * s1)) * numpy.exp(s1 * t) + (A2 / (C * s2)) * numpy.exp(s2 * t)

    U_R_ana = I_ana * R
    U_L_ana = V - U_R_ana - U_C_ana
    U_R_sim = U0[:, 0] - U0[:, 1]
    U_L_sim = U0[:, 1] - U0[:, 2]
    U_C_sim = U0[:, 2]
    I_sim = I[:, 0]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7))
    fig.suptitle("RLC_series: R=10 Ом, L=0.01 Гн, C=100 мкФ, V=10 В", fontsize=13)
    ax1.set_title("Напряжения (ветви 1 - R, 2 - L, 3 - C)")
    ax1.plot(t * 1e3, U_R_sim, label="U_R(Доммель)", color="blue")
    ax1.plot(t * 1e3, U_R_ana, "--", label="U_R(аналит)", color="blue", alpha=0.5)
    ax1.plot(t * 1e3, U_L_sim, label="U_L(Доммель)", color="red")
    ax1.plot(t * 1e3, U_L_ana, "--", label="U_L(аналит)", color="red", alpha=0.5)
    ax1.plot(t * 1e3, U_C_sim, label="U_C(Доммель)", color="orange")
    ax1.plot(t * 1e3, U_C_ana, "--", label="U_C(аналит)", color="orange", alpha=0.5)
    ax1.set_xlabel("t, мс")
    ax1.set_ylabel("U, В")
    ax1.legend()
    ax1.grid(True)

    ax2.set_title("Ток")
    ax2.plot(t * 1e3, I_sim, label="I(Доммель)", color="green")
    ax2.plot(t * 1e3, I_ana, "--", label="I(аналит.)", color="green", alpha=0.5)
    ax2.set_xlabel("t, мс")
    ax2.set_ylabel("I, А")
    ax2.legend()
    ax2.grid(True)

    plt.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_dir / "rlc_series.png", dpi=120)
    plt.close()

def plot_r_series(results: dict, out_dir: Path):
    t, I, U0, dt = results["r_series.json"]
    U_R1_sim = U0[:, 0] - U0[:, 1]
    U_R2_sim = U0[:, 1]
    I_sim = I[:, 0]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7))
    fig.suptitle("R_series: R1=100 Ом, R2=200 Ом, V=10 В", fontsize=13)
    ax1.set_title("Напряжения (ветви 1 - R1, 2 - R2)")
    ax1.plot(t * 1e3, U_R1_sim, label="U_R1", color="blue")
    ax1.plot(t * 1e3, U_R2_sim, label="U_R2", color="red")
    ax1.set_xlabel("t, мс")
    ax1.set_ylabel("U, В")
    ax1.legend()
    ax1.grid(True)

    ax2.set_title("Ток")
    ax2.plot(t * 1e3, I_sim, label="I", color="green")
    ax2.set_xlabel("t, мс")
    ax2.set_ylabel("I, А")
    ax2.legend()
    ax2.grid(True)

    plt.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_dir / "r_series.png", dpi=120)
    plt.close()

def plot_r_parallel(results: dict, out_dir: Path):
    t, I, U0, dt = results["r_parallel.json"]
    U_sim = U0[:, 0]
    I_R1_sim = I[:, 1]
    I_R2_sim = I[:, 2]
    I_src_sim = I[:, 0]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7))
    fig.suptitle("R_parallel: R1=100 Ом, R2=200 Ом, V=10 В", fontsize=13)
    ax1.set_title("Напряжение (общее для R1 и R2)")
    ax1.plot(t * 1e3, U_sim, label="U", color="blue")
    ax1.set_xlabel("t, мс")
    ax1.set_ylabel("U, В")
    ax1.legend()
    ax1.grid(True)

    ax2.set_title("Токи (ветви 1 - R1, 2 - R2)")
    ax2.plot(t * 1e3, I_R1_sim, label="I_R1", color="red")
    ax2.plot(t * 1e3, I_R2_sim, label="I_R2", color="orange")
    ax2.plot(t * 1e3, I_src_sim, label="I (источник)", color="green", linestyle="--")
    ax2.set_xlabel("t, мс")
    ax2.set_ylabel("I, А")
    ax2.legend()
    ax2.grid(True)

    plt.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_dir / "r_parallel.png", dpi=120)
    plt.close()
# рисует столбчатую диаграмму (гистограмму) для сравнения времени выполнения трёх способов расчёта
def plot_timing(timings: dict, out_dir: Path): #словарь, где ключи — названия способов, а значения — время в секундах;папка, в которую нужно сохранить картинку
    fig, ax = plt.subplots(figsize=(9, 7)) #создаёт окно для графика и оси
    ax.bar(timings.keys(), timings.values()) # построение столбчатой диаграммы, список названий столбцов, список соответствующих значений
    ax.set_title("Сравнение времени выполнения расчёта трёх схем", fontsize=13) #Устанавливает заголовок графика размером шрифта 13
    ax.set_ylabel("Время, с")
    plt.tight_layout() #автоматически подгоняет элементы графика (чтобы заголовок и подписи не обрезались)
    out_dir.mkdir(parents=True, exist_ok=True) #создает папку, создаются все недостающие родительские папки автоматически
    plt.savefig(out_dir / "time_method_comparison.png", dpi=120) #Сохраняет график; папка/имя файла
    plt.close() #закрывает текущий график и освобождает память, которую он занимал

# ====================== Главная функция ======================
def main():
    n_steps = int(input("Количество точек: "))
    tests_dir = Path(__file__).parent / "tests" # tests лежат JSON-файлы с описанием электрических схем
    configs = [
        ("rl.json", str(tests_dir / "rl.json")),
        ("rc.json", str(tests_dir / "rc.json")),
        ("rlc_series.json", str(tests_dir / "rlc_series.json")),
        ("r_series.json", str(tests_dir / "r_series.json")),
        ("r_parallel.json", str(tests_dir / "r_parallel.json"))
    ]  #Полный путь к файлу
#Замеры времени
    # 1. Однопоточный расчёт
    t0 = time.perf_counter() #возвращает очень точное текущее время в секундах
    results_single = run_onethread(configs, n_steps) #вызывается функция, которая запускает однопоточный расчёт всех схем
    t_single = time.perf_counter() - t0

    # 2. Многопоточный расчёт
    t0 = time.perf_counter()
    results_threads = run_threading(configs, n_steps) # запускает многопоточный расчёт всех схем и сохраняет полученные результаты в переменную results_threads
    t_threads = time.perf_counter() - t0

    # 3. Многопроцессорный расчёт
    t0 = time.perf_counter()
    results_mp = run_multiprocessing(configs, n_steps)
    t_mp = time.perf_counter() - t0

    # Вывод результатов
    print(f"Однопоточный:      {t_single:.5f} с")
    print(f"Многопоточный:     {t_threads:.5f} с  (ускорение {t_single / t_threads:.2f}x)")
    print(f"Многоядерный:      {t_mp:.5f} с  (ускорение {t_single / t_mp:.2f}x)")

    timings = {
        "Однопоточный": t_single,
        "Многопоточный": t_threads,
        "Многоядерный": t_mp,
    }

    base_out = Path(__file__).parent #хранит путь к папке, в которой находится текущий Python-файл



    # Графики для однопоточного варианта
    plot_rl(results_single, base_out / "singlethread")
    plot_rc(results_single, base_out / "singlethread")
    plot_rlc(results_single, base_out / "singlethread")
    plot_r_series(results_single, base_out / "singlethread")
    plot_r_parallel(results_single, base_out / "singlethread")

    # Графики для многопоточного варианта
    plot_rl(results_threads, base_out / "threads")
    plot_rc(results_threads, base_out / "threads")
    plot_rlc(results_threads, base_out / "threads")
    plot_r_series(results_threads, base_out / "threads")
    plot_r_parallel(results_threads, base_out / "threads")

    # Графики для многопроцессорного варианта
    plot_rl(results_mp, base_out / "multiprocessing")
    plot_rc(results_mp, base_out / "multiprocessing")
    plot_rlc(results_mp, base_out / "multiprocessing")
    plot_r_series(results_mp, base_out / "multiprocessing")
    plot_r_parallel(results_mp, base_out / "multiprocessing")

    plot_timing(timings, base_out) # столбчатую диаграмму сравнения времени


if __name__ == "__main__":
    main()
    print('Количество ядер:',multiprocessing.cpu_count())