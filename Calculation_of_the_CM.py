
from pint import UnitRegistry, Quantity
from math import exp, log, sqrt
import CoolProp.CoolProp as CP
from dataclasses import dataclass
from typing import Union, Optional
import os
import threading
from time import sleep
from tkinter import *
from tkinter.ttk import Combobox


"""
'Программа расчета прецизионного кондиционера'
Автор: Данила Гаврилов
Дата: 28.10.2025
"""

#Инициализация системы единиц измерения
ureg = UnitRegistry()

class PhysicsConfig:

    # Значения по умолчанию в GUI
    DEFAULT_EVAP = 7
    DEFAULT_SUBCOOLING = 4
    DEFAULT_SUPERHEAT = 7
    DEFAULT_CONDENSER_DELTA_T = 15
    FREONS = ['R410A', 'R134a']

    # Общие физические константы
    HEAT_CAPACITY_OF_AIR = 1.026 * ureg.kJ / (ureg.kg * ureg.grad)
    HEAT_CAPACITY_OF_WATER = 4.2 * ureg.kJ / (ureg.kg * ureg.grad)
    AIR_DENSITY = 1.2 * ureg.kg / ureg.m ** 3
    WATER_DENSITY = 1000 * ureg.kg / ureg.m ** 3

    # Константы стандартных значений для расчетов
    DEFAULT_CONDENSER_DELTA_P = 150 * ureg.Pa
    DEFAULT_SUPPLY_DELTA_P = 450 * ureg.Pa
    DEFAULT_ISENTROPIC_EFFICIENCY = 0.8
    DEFAULT_COMPRESSOR_EFFICIENCY = 0.88
    DEFAULT_FAN_EFFICIENCY = 0.55


class AirStatePoint:
    """
    Класс для представления состояние воздуха с термодинамическими параметрами.
    Вычисляет все параметры точки по любым двум известным характеристикам.
    """

    # Константы для расчетов с влажным воздухом
    ALPHA = 17.504
    BETTA = 241.2 * ureg.grad
    BAROMETRIC_PRESSURE = 99700 * ureg.Pa
    R_DRY_AIR = 287.055 * ureg.J / (ureg.kg * ureg.grad)
    R_WATER_VAPOR = 461.52 * ureg.J / (ureg.kg * ureg.grad)
    r_EVAPORATE_OF_WATER = 2501 * ureg.kJ / ureg.kg  # r_0
    WATER_VAPOR_HEAT_CAPACITY = 1.86 * ureg.kJ / (ureg.kg * ureg.grad)  # c_вод_пар


    def __init__(self,
                 name: str = 'Unnamed',
                 temp: Quantity = None,
                 relative_humidity: Quantity = None,
                 absolute_humidity: Quantity = None,
                 enthalpy: Quantity = None,
                 saturated_vapor_pressure: Quantity = None):

        self.name = name
        self.temp = temp
        self.relative_humidity = relative_humidity
        self.absolute_humidity = absolute_humidity
        self.enthalpy = enthalpy
        self.physics = PhysicsConfig()
        self.saturated_vapor_pressure = saturated_vapor_pressure
        self.calculate_missing_parameters()

    def calculate_missing_parameters(self):
        """Вычисляет и записывает остальные параметры точки воздуха по любым 2-ум параметрам."""
        if self.temp is not None and self.relative_humidity is not None:
            self.calculate_parameters_by_T_and_RH()
        elif self.temp is not None and self.absolute_humidity is not None:
            self.calculate_parameters_by_T_and_d()
        elif self.enthalpy is not None and self.absolute_humidity is not None:
            self.calculate_parameters_by_I_and_d()
        elif self.relative_humidity is not None and self.absolute_humidity is not None:
            self.calculate_parameters_by_d_and_RH()

    def calculate_parameters_by_T_and_RH(self):
        """
        Вычисляет и сохраняет все параметры точки по температуре (T)
        и относительной влажности (RH).
        """
        self.calculate_saturated_vapor_pressure()
        self.calculate_absolute_humidity()
        self.calculate_enthalpy()

    def calculate_parameters_by_T_and_d(self):
        """
        Вычисляет и сохраняет все параметры точки по температуре (T)
        и влагосодержанию (d).
        """
        self.calculate_enthalpy()
        self.calculate_relative_humidity()

    def calculate_parameters_by_I_and_d(self):
        """
        Вычисляет и сохраняет все параметры точки по энтальпии (I)
        и влагосодержанию (d).
        """
        self.calculate_temp()
        self.calculate_relative_humidity()

    def calculate_parameters_by_d_and_RH(self):
        """
        Вычисляет и сохраняет все параметры точки по влагосодержанию (d)
         и относительной влажности (RH).
         """
        self.calculate_saturated_vapor_pressure_2()
        self.calculate_temp_2()
        self.calculate_enthalpy()

    def calculate_saturated_vapor_pressure(self):
        """
        Вычисляет и сохраняет давление(парциальное) насыщенных паров воды
        от их температуры (T).
        """
        A = self.__class__.ALPHA
        B = self.__class__.BETTA

        self.saturated_vapor_pressure = 611.2 * exp((A * self.temp) / (B + self.temp)) * ureg.Pa

    def calculate_absolute_humidity(self):
        """
        Вычисляет и сохраняет абсолютное влагосодержание (d)
        от относительной влажности (RH).
        """
        R_air = self.__class__.R_DRY_AIR
        R_wv = self.__class__.R_WATER_VAPOR
        P_b = self.__class__.BAROMETRIC_PRESSURE

        absolute_humidity = \
            ((R_air / R_wv) * (self.relative_humidity * self.saturated_vapor_pressure) /
             (P_b - self.relative_humidity * self.saturated_vapor_pressure))

        self.absolute_humidity = absolute_humidity.to(ureg.gram / ureg.kg)

    def calculate_enthalpy(self):
        """
        Вычисляет и сохраняет энтальпию (I) по температуре (T)
        и влагосодержанию (d).
        """
        self.enthalpy = (self.physics.HEAT_CAPACITY_OF_AIR * self.temp + self.absolute_humidity *
                         (self.r_EVAPORATE_OF_WATER + self.WATER_VAPOR_HEAT_CAPACITY * self.temp))

    def calculate_relative_humidity(self):
        """
        Вычисляет и сохраняет относительную влажность (f)
        по влагосодержанию (d).
        """
        self.calculate_saturated_vapor_pressure()

        P_b = self.__class__.BAROMETRIC_PRESSURE
        R_wv = self.__class__.R_WATER_VAPOR
        R_air = self.__class__.R_DRY_AIR

        self.relative_humidity = \
            (self.absolute_humidity * P_b /
             ((self.absolute_humidity + R_air /R_wv) * self.saturated_vapor_pressure))

    def calculate_temp(self):
        """
        Вычисляет и сохраняет температуру (T) по энтальпии (I)
        и влагосодержанию (d).
        """
        r_wat = self.__class__.r_EVAPORATE_OF_WATER
        c_vap = self.__class__.WATER_VAPOR_HEAT_CAPACITY
        c_air = self.physics.HEAT_CAPACITY_OF_AIR

        self.temp = ((self.enthalpy - self.absolute_humidity * r_wat)/
                     (c_air + self.absolute_humidity * c_vap))

    def calculate_saturated_vapor_pressure_2(self):
        """
        Вычисляет и сохраняет давление(парциальное) насыщенных
        паров воды от влагосодержания (d).
        """
        R_vap = self.__class__.R_WATER_VAPOR
        R_air = self.__class__.R_DRY_AIR
        P_b = self.__class__.BAROMETRIC_PRESSURE

        self.saturated_vapor_pressure = (
            (self.absolute_humidity * P_b /
             ((self.absolute_humidity + R_air / R_vap) * self.relative_humidity)).to(ureg.Pa))

    def calculate_temp_2(self):
        """
        Вычисляет и сохраняет температуру (T)
        по давлению насыщенных паров (d).
        """
        A = self.__class__.ALPHA
        B = self.__class__.BETTA

        self.temp = (B * log(self.saturated_vapor_pressure / (611.2 * ureg.Pa)) /
                     (A - log(self.saturated_vapor_pressure / (611.2 * ureg.Pa))))


class AirStateIO:
    """Позволяет ввести параметры с клавиатуры и вывести характеристики точки"""

    @staticmethod
    def input_parameters(name: str = 'Unknown') -> Optional[AirStatePoint]:
        """Ввод параметров с клавиатуры."""
        try:
            #print(f'\nВведите параметры для: {name}')
            #temp_input = get_float('Температура (°C)') * ureg.grad
            temp_input = 30 * ureg.grad
            temp = AirStateValidator.validate_input_temp(temp_input, name)

            #rh_input = get_float('Относительная влажность (%)')
            rh_input = 0.3
            relative_humidity = AirStateValidator.validate_input_humidity(rh_input, name)

            state_point = AirStatePoint(name, temp, relative_humidity)
            return state_point

        except Exception as error:
            print(f"Ошибка при вводе данных: {error}")
            return None

    @staticmethod
    def get_string_info(state_points: dict[str: AirStatePoint]) -> str:
        """Выводит основные характеристики точки."""
        lines = []
        lines.append('=' * StyleConfig.NUM_OF_EQUALS)
        lines.append("ПАРАМЕТРЫ ВОЗДУХА")
        for air_state in state_points.values():
            try:
                lines.append('-' * StyleConfig.NUM_OF_DASHES)
                lines.append(f'Точка:  {air_state.name}')
                lines.append(f'Температура:                   {air_state.temp:.1f~P}')
                lines.append(f'Влажность:                     {air_state.relative_humidity.m:.1%}')
                lines.append(f'Влагосодержание:               {air_state.absolute_humidity:.2f~P}')
                lines.append(f'Энтальпия:                     {air_state.enthalpy:.2f~P}')
            except Exception as error:
                 print(f"Ошибка при выводе данных точки {air_state}: {error}")
        return '\n'.join(lines) + '\n'


class AirStateValidator:
    """
    Проверяет корректность введенных значений.
    Влажность должна быть в диапазоне: [0,1], температура [-60, 120].
    """

    @staticmethod
    def validate_input_humidity(humidity: float, point_name: str) -> Quantity:
        try:
            if 0 <= humidity <= 1:
                return humidity * ureg.dimensionless
            elif 1 < humidity <= 100:
                return humidity / 100 * ureg.dimensionless
            else:
                raise ValueError('Влажность вне допустимого диапазона!')

        except (ValueError, TypeError) as e:
            print(f'Ошибка в значении влажности = {humidity}, точки {point_name}: {e}')
            # Возвращаем значения по умолчанию
            return 0.5 * ureg.dimensionless

    @staticmethod
    def validate_input_temp(temp: Quantity, point_name: str) -> Quantity:
        try:
            if -60 <= temp.m <= 120:
                return temp
            else:
                raise ValueError('Температура вне допустимого диапазона!')

        except (ValueError, TypeError) as e:
            print(f'Ошибка в значении температуры = {temp}, точки {point_name}: {e}')
            # Возвращаем значения по умолчанию
            return 20 * ureg.grad


@dataclass
class CalculationResult:
    """Результаты полного расчета системы"""
    cooling_capacity: Quantity
    sensible_capacity: Quantity
    latent_capacity: Quantity
    refrigerant: str
    temp_evap: Quantity
    temp_cond: Quantity
    superheat: Quantity
    subcooling: Quantity
    cycle_points: dict
    systems: dict
    state_points: dict


class GUI_mistakes:

    def __init__(self):
        self.window = Tk()
        self.window.title("Окно неполадок")
        self.window.geometry("1000x100")
        self.window.resizable(True, True)

    def show_mistake(self, text):

        label_error = Label(master=self.window, text=text, font=('Arial Bold', 13),
                                    relief=GROOVE, width=100, justify=LEFT, anchor='nw')
        label_error.place(x=30,y=30)
        self.window.mainloop()


class StyleConfig:

    # Фреймы
    FRAME_STYLE = {'relief': "ridge", 'bd': 2}

    # Расположение фреймов
    FRAME_RESULTS_X = 410
    FRAME_RESULTS_Y = 20
    FRAME_RESULTS_WIDTH = 855
    FRAME_RESULTS_HEIGHT = 740

    FRAME_MAIN_X = 20
    FRAME_MAIN_Y = 20
    FRAME_MAIN_WIDTH = 380
    FRAME_MAIN_HEIGHT = 450

    FRAME_CONTROL_X = 20
    FRAME_CONTROL_Y = 490
    FRAME_CONTROL_WIDTH = 380
    FRAME_CONTROL_HEIGHT = 190

    # Цвета
    COLOR_BG = '#f0f8ff'
    COLOR_ACCENT = '#4682b4'
    COLOR_SUCCESS = '#ADFF2F'
    COLOR_EXPORT = '#ADD8E6'
    COLOR_WARNING = '#FFD700'
    COLOR_ERROR = '#FF6347'
    COLOR_CALCULATION='#A9A9A9'


    # Параметры системы, вводимые пользователем (внутри FRAME_MAIN)
    PARAMETER_FONT = ('Arial Bold', 13)
    PARAMETER_LABEL_WIDTH = 23
    PARAMETER_ENTRY_WIDTH = 8
    PARAMETER_DIMENSION_WIDTH = 4

    ROW_OF_PARAMETER_PADX = 8
    ROW_OF_PARAMETER_PADY = 7


    # Кнопки, статусы, управление (внутри FRAME_CONTROL )
    FRAME_CONTROL_FONT = ('Arial Bold', 12)

    FRAME_CONTROL_X0 = 10
    FRAME_CONTROL_Y0 = 10
    FRAME_CONTROL_LABEL_WIDTH = 10
    FRAME_CONTROL_STATUS_WIDTH = 27
    FRAME_CONTROL_STATUS_DELTA_X = 105
    FRAME_CONTROL_BTN_CALC_DELTA_Y = 65
    FRAME_CONTROL_BTN_EXP_DELTA_X = 213
    FRAME_CONTROL_FILENAME_DELTA_Y = 130
    FRAME_CONTROL_FILENAME_ENTRY_DELTA_X = 105
    FRAME_CONTROL_FILENAME_ENTRY_WIDTH = 27

    # Кнопка (внутри FRAME_CONTROL)
    BUTTON_FONT = ('Arial Bold', 12)
    BUTTON_WIDTH = 10
    BUTTON_STYLE = {
        'activebackground': '#4682b4',  # Цвет при наведении
        'activeforeground': 'white',
        'relief': 'raised',  # Стиль 3D-эффекта
        'bd': 3,  # Толщина рамки
        'padx': 20,
        'pady': 10,
        'cursor': 'hand2'  # Курсор при наведении
    }

    # Результаты расчёта (внутри FRAME_RESULTS )
    FRAME_RESULTS_FONT = ('Courier New', 11)
    FRAME_RESULTS_LABEL_WIDTH = 45
    FRAME_RESULTS_X0 = 10
    FRAME_RESULTS_YO = 10
    FRAME_RESULTS_DELTA_X = 420

    # Длина полос разделения текста в выводе результата
    NUM_OF_DASHES = 45
    NUM_OF_EQUALS = 45

#class WidgetFactory:


class ACCalculatorGUI:
    """ GUI-интерфейс"""

    def __init__(self):
        self.window = Tk()
        self.input_data: dict[str, Entry] = {}
        self.style = StyleConfig()
        self.physics = PhysicsConfig()
        self.calculation_in_progress = False
        self.show_result_frame = False

        self.create_style_of_window()
        self.create_frames(self.show_result_frame)
        self.create_widgets()
        #self.set_default_values()

    def create_style_of_window(self):
        self.window.title("Расчет прецизионного кондиционера")
        self.window.geometry("1300x800")
        self.window.resizable(True, True)
        self.window.configure(bg=self.style.COLOR_BG)

    def create_parameter_input_row(self, text, dimension, row, default_value="") -> Entry:
        """
        Создание строки параметра: название - ячейка ввода - размерность.
        Возвращает значение введенное в ячейку ввода.
        """
        padx = self.style.ROW_OF_PARAMETER_PADX
        pady = self.style.ROW_OF_PARAMETER_PADY

        lbl_name = self.create_label_parameter(text)
        txt_entry = self.create_entry_parameter()
        lbl_dimension = self.create_dimension(dimension)

        # Вставка значения по умолчанию, если существует
        if default_value:
            txt_entry.insert(0, default_value)

        # Размещение в формате: название - ячейка ввода - размерность
        lbl_name.grid(row=row, column=0, padx=padx, pady=pady)
        txt_entry.grid(row=row, column=1, padx=padx, pady=pady)
        lbl_dimension.grid(row=row, column=2, padx=padx, pady=pady, sticky="w")

        return txt_entry

    def create_label_parameter(self, text: str) -> Label:
        """Создание стиля ячейки наименования параметра"""

        label_parameter = Label(master=self.main_frame,
                                text=text,
                                font=self.style.PARAMETER_FONT,
                                relief=GROOVE,
                                width=self.style.PARAMETER_LABEL_WIDTH,
                                bg=self.style.COLOR_BG,
                                )
        return label_parameter

    def create_entry_parameter(self) -> Entry:
        """Создание стиля ячейки ввода"""

        text_entry = Entry(master=self.main_frame,
                           font=self.style.PARAMETER_FONT,
                           relief=GROOVE,
                           width=self.style.PARAMETER_ENTRY_WIDTH, )
        return text_entry

    def create_dimension(self, dimension: str) -> Label:
        """Создание стиля размерной ячейки"""

        label_parameter = Label(master=self.main_frame,
                                text=dimension,
                                font=self.style.PARAMETER_FONT,
                                width=self.style.PARAMETER_DIMENSION_WIDTH,
                                anchor='w',
                                bg=self.style.COLOR_BG
                                )
        return label_parameter

    def create_button(self, master, text: str, command) -> Button:
        """Создание стиля системных кнопок"""

        button = Button(master=master,
                        text=text,
                        width=self.style.BUTTON_WIDTH,
                        height=1,
                        font=self.style.BUTTON_FONT,
                        bg=self.style.COLOR_BG,
                        command=command,
                        **self.style.BUTTON_STYLE)
        return button

    def create_combobox_row(self, text, row, names ):
        """Создание стиля раскрывающегося списка с текстом перед ним"""

        width = self.style.PARAMETER_ENTRY_WIDTH - 2
        height = 30
        selected_value = StringVar()
        selected_value.set(names[0] if names else "")

        lbl_before_combobox = self.create_label_parameter(text)

        def change_combobox(evt):
            selected_value.set(combobox.get())
        combobox = Combobox(self.main_frame, state = 'readonly')
        combobox.configure(values = names, font = self.style.PARAMETER_FONT , width = width , height = height )
        combobox.current(0)
        combobox.bind('<<ComboboxSelected>>', change_combobox)

        # Размещение в формате: название - список с возможностью выбора
        lbl_before_combobox.grid(row=row, column=0, padx=8, pady=7)
        combobox.grid(row=row, column=1, padx=8, pady=7)

        return selected_value


    def check_correctness_of_physics(self):

        if self.input_data['cooling_capacity'] <= 0:
            self.label_warning.configure(text='Ошибка!\nОтрицательная холод. мощность.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not -10 <= self.input_data["temp_cold"] <= 40:
            self.label_warning.configure(text='Ошибка!\nНекорректная температура\nвыхода.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 10 <= self.input_data["temp_hot"] <= 60:
            self.label_warning.configure(text='Ошибка!\nНекорректная температура\nвхода.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 0 <= self.input_data["temp_outside"] <= 75:
            self.label_warning.configure(text='Ошибка!\nНекорректная температура\nнаружного воздуха.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 0 <= self.input_data['relative_humidity_hot'] <= 1:
            self.label_warning.configure(text='Ошибка!\nНекорректная влажность\nвхода.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 0 <= self.input_data["relative_humidity_outside"] <= 1:
            self.label_warning.configure(text='Ошибка!\nНекорректная влажность\nнаружного воздуха.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 1 <= self.input_data["delta_temp_cond"] <= 25:
            self.label_warning.configure(text='Ошибка!\nНекорректный dT воздуха\nна конденсаторе.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not -20 <= self.input_data["temp_evap"] <= 15:
            self.label_warning.configure(text='Ошибка!\nНекорректная температура\nкипения.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 0.1 <= self.input_data["superheat"] <= 25:
            self.label_warning.configure(text='Ошибка!\nНекорректный перегрев.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if not 0 <= self.input_data["subcooling"] <= 15:
            self.label_warning.configure(text='Ошибка!\nНекорректное переохлаждение.',
                                         bg = self.style.COLOR_ERROR)
            return False

        if self.input_data["temp_cold"] > self.input_data["temp_hot"]:
            self.label_warning.configure(text='Ошибка!\nВоздух не может нагреваться.',
                                         bg = self.style.COLOR_ERROR)
            return False


        return True


    def validate_inputs(self):
        """
        Проверка корректности введенных данных:
        ячейки не пустые; введенные значения - типа float.
        """
        # Проверка, что все ячейки не пустые
        for val in self.input_data.values():
            if not val:
                self.label_warning.configure(text = 'Заполните все значения!',
                                             bg = self.style.COLOR_WARNING)
                return False

        # Проверка, что все ячейки заполнены значениями float
        for key, val in self.input_data.items():
            try:
                if key != 'refrigerant':
                    val_float = float(val)
                    if key == "relative_humidity_hot" or key == "relative_humidity_outside":
                        self.input_data[key] = val_float / 100
                        continue
                    self.input_data[key] = val_float
            except:
                self.label_warning.configure(text='Некорректный формат!',
                                             bg = self.style.COLOR_WARNING)
                return False

        if self.check_correctness_of_physics() is False:
            return False

        return True

    def run(self):
        """Запуск главного цикла"""
        self.window.mainloop()

    def save_and_calculate(self):

        """
        Сохранение введенных значений в словарь.
        Запуск программы расчёта.
        """
        self.input_data['cooling_capacity'] = self.cooling_capacity_entry.get()
        self.input_data["temp_cold"] = self.temp_cold_entry.get()
        self.input_data["temp_hot"] = self.temp_hot_entry.get()
        self.input_data['relative_humidity_hot'] = self.RH_hot_entry.get()
        self.input_data["temp_outside"] = self.temp_outside_entry.get()
        self.input_data["relative_humidity_outside"] = self.RH_outside_entry.get()
        self.input_data["delta_temp_cond"] = self.delta_temp_cond_entry.get()
        self.input_data['refrigerant'] = self.refrigerant_entry.get()
        self.input_data["temp_evap"] = self.temp_evap_entry.get()
        self.input_data["superheat"] = self.superheat_entry.get()
        self.input_data["subcooling"] = self.subcooling_entry.get()

        self.start_calculation()

    def start_calculation(self):
        """
        Проверяет наполнение строк на корректность.
        Запускает расчёт.
        """
        if self.validate_inputs():
            # Функция вызывается при завершении дочернего потока,
            # с переданными в неё результатами расчета.
            def calculation_callback(results):
                # Эта функция будет вызвана когда расчет завершится
                self.on_calculation_complete(results)

            self.label_warning.configure(text='Расчет выполняется...',
                                         bg = self.style.COLOR_CALCULATION)

            # Запуск дочернего потока - расчёт холодильной машины
            calculation_thread = threading.Thread(target = calculate_cooling_machine,
                                                  args = (self.input_data, calculation_callback))
            calculation_thread.daemon = True
            calculation_thread.start()

    def on_calculation_complete(self, results):
        # Обновляем GUI в основном потоке
        self.window.after(0, lambda: self.update_with_results(results))

    def update_with_results(self, results):
        """ Сохранение результатов расчета и вывод их на экран. """
        self.label_warning.configure(text='Расчет выполнен.',
                                     bg = self.style.COLOR_SUCCESS)
        self.results = results
        self.display_results()

    def display_results(self):

        show_result_frame = True
        self.create_frames(show_result_frame)

        # 2 столбца данных результата расчета
        text = (get_basic_parameters_string(self.results) +
                get_parameters_of_system(self.results.systems))

        text_2 = (AirStateIO.get_string_info(self.results.state_points) +
                 get_cycle_points_string(self.results.cycle_points))

        # Наполнение фрема результатами расчета
        self.label_result_1 = Label(master=self.results_frame,
                                    text=text,
                                    font=self.style.FRAME_RESULTS_FONT,
                                    relief=GROOVE,
                                    width=self.style.FRAME_RESULTS_LABEL_WIDTH ,
                                    justify=LEFT,
                                    anchor = 'nw')

        self.label_result_1.place(x = self.style.FRAME_RESULTS_X0,
                                  y = self.style.FRAME_RESULTS_YO)

        self.label_result_2 = Label(master=self.results_frame,
                                    text=text_2,
                                    font=self.style.FRAME_RESULTS_FONT,
                                    relief=GROOVE,
                                    width=self.style.FRAME_RESULTS_LABEL_WIDTH,
                                    justify=LEFT,
                                    anchor = 'nw')

        self.label_result_2.place(x=self.style.FRAME_RESULTS_X0 + self.style.FRAME_RESULTS_DELTA_X,
                                  y = self.style.FRAME_RESULTS_YO)

        # Создание виджетов для экспорта
        self.create_widgets_export()


    def create_widgets_export(self):

        default_filename = 'Calculation_1'

        # создание кнопки экспорта
        self.button_export = self.create_button(self.control_frame,
                                                'Экспортировать',
                                                command=self.export)

        self.button_export.place(x = self.style.FRAME_CONTROL_X0 + self.style.FRAME_CONTROL_BTN_EXP_DELTA_X ,
                                 y = self.style.FRAME_CONTROL_Y0 + self.style.FRAME_CONTROL_BTN_CALC_DELTA_Y)

        # Ввод название файла
        self.label_filename = Label(master=self.control_frame,
                                    text='Имя файла:',
                                    font=self.style.FRAME_CONTROL_FONT,
                                    relief=GROOVE,
                                    width=self.style.FRAME_CONTROL_LABEL_WIDTH,
                                    justify=LEFT,
                                    anchor='nw',
                                    bg = self.style.COLOR_BG)

        self.label_filename.place(x = self.style.FRAME_CONTROL_X0,
                                  y = self.style.FRAME_CONTROL_Y0 + self.style.FRAME_CONTROL_FILENAME_DELTA_Y )

        self.entry_filename = Entry(master=self.control_frame,
                                    font=self.style.FRAME_CONTROL_FONT,
                                    relief=GROOVE,
                                    width=self.style.FRAME_CONTROL_FILENAME_ENTRY_WIDTH, )

        self.entry_filename.place(x = self.style.FRAME_CONTROL_X0 + self.style.FRAME_CONTROL_FILENAME_ENTRY_DELTA_X,
                                  y = self.style.FRAME_CONTROL_Y0 + self.style.FRAME_CONTROL_FILENAME_DELTA_Y)

        self.entry_filename.insert(0, default_filename)

    def export(self):
        filename = self.entry_filename.get()
        format_type = 'txt'

        export_data(self.results, format_type, filename)
        self.label_warning.configure(text='Экспорт произведен.',
                                     bg = self.style.COLOR_EXPORT)

    def create_frames(self, show_results_frame = False):

        frame_style = self.style.FRAME_STYLE

        # Фрейм результатами расчета холодильной машины
        if show_results_frame is True:
            self.results_frame = Frame(self.window, bg = self.style.COLOR_BG, **frame_style)
            self.results_frame.place(x = self.style.FRAME_RESULTS_X,
                                     y = self.style.FRAME_RESULTS_Y,
                                     width = self.style.FRAME_RESULTS_WIDTH,
                                     height = self.style.FRAME_RESULTS_HEIGHT)
            return None

        # Фрейм с основными значениями системы, вводимые пользователем
        self.main_frame = Frame(self.window, bg = self.style.COLOR_BG, **frame_style)
        self.main_frame.place(x=self.style.FRAME_MAIN_X,
                              y=self.style.FRAME_MAIN_Y,
                              width=self.style.FRAME_MAIN_WIDTH,
                              height=self.style.FRAME_MAIN_HEIGHT)

        # Фрейм управления (кнопки, окна статусов)
        self.control_frame = Frame(self.window, bg = self.style.COLOR_BG, **frame_style)
        self.control_frame.place(x=self.style.FRAME_CONTROL_X,
                                 y=self.style.FRAME_CONTROL_Y,
                                 width=self.style.FRAME_CONTROL_WIDTH,
                                 height=self.style.FRAME_CONTROL_HEIGHT)
        return None

    def create_widgets(self):
        """
        Наполнение окна строками с вводом параметров Холодильной машины,
        сервисными кнопками и контекстной строкой.
        """

        self.cooling_capacity_entry = (
            self.create_parameter_input_row(text = 'Холодильная мощность:',
                                            dimension =  'кВт',
                                            row = 0))

        self.temp_cold_entry = (
            self.create_parameter_input_row(text ='Температура на выходе:',
                                             dimension = '°C',
                                             row = 1 ))

        self.temp_hot_entry =\
            self.create_parameter_input_row(text='Температура на входе:',
                                             dimension='°C',
                                             row=2)

        self.RH_hot_entry = (
            self.create_parameter_input_row(text='Влажность на входе:',
                                            dimension='%',
                                            row=3))

        self.temp_outside_entry = (
            self.create_parameter_input_row(text='Температура наружного\n воздуха:',
                                                dimension='°C',
                                                row=4))

        self.RH_outside_entry= (
            self.create_parameter_input_row(text='Влажность наружного\n воздуха:',
                                                dimension='%',
                                                row=5))

        self.delta_temp_cond_entry = (
            self.create_parameter_input_row(text='Температурный перепад\n конденсатора:',
                                                  dimension='°C',
                                                  row=6,
                                                  default_value=self.physics.DEFAULT_CONDENSER_DELTA_T))

        self.refrigerant_entry = (
            self.create_combobox_row(text='Хладагент',
                                     row=7,
                                     names=self.physics.FREONS))

        self.temp_evap_entry = (
            self.create_parameter_input_row(text='Температура кипения:',
                                             dimension='°C',
                                             row=8,
                                             default_value=self.physics.DEFAULT_EVAP))

        self.superheat_entry = (
            self.create_parameter_input_row(text='Перегрев:',
                                             dimension='°C',
                                             row=9,
                                             default_value=self.physics.DEFAULT_SUPERHEAT))

        self.subcooling_entry = (
            self.create_parameter_input_row(text='Переохлаждение:',
                                             dimension='°C',
                                             row=10,
                                             default_value=self.physics.DEFAULT_SUBCOOLING))
        # Слово Статус: перед контекстной строкой
        self.label_status = Label(master=self.control_frame,
                                  text='Статус:',
                                  font = self.style.FRAME_CONTROL_FONT,
                                  relief=GROOVE,
                                  width=self.style.FRAME_CONTROL_LABEL_WIDTH,
                                  bg = self.style.COLOR_BG)

        self.label_status.place(x=self.style.FRAME_CONTROL_X0,
                                y=self.style.FRAME_CONTROL_Y0)

        # Контекстная строка, выводящая статус расчёта
        self.label_warning = Label(master=self.control_frame,
                                   text='Ожидание ввода данных.',
                                   font=self.style.FRAME_CONTROL_FONT,
                                   relief=GROOVE,
                                   width=self.style.FRAME_CONTROL_STATUS_WIDTH )

        self.label_warning.place(x=self.style.FRAME_CONTROL_X0 + self.style.FRAME_CONTROL_STATUS_DELTA_X,
                                 y=self.style.FRAME_CONTROL_Y0)

        # Кнопка расчёта
        self.button_calc = self.create_button(self.control_frame,
                                              text = 'Рассчитать',
                                              command = self.save_and_calculate)

        self.button_calc.place(x=self.style.FRAME_CONTROL_X0,
                               y=self.style.FRAME_CONTROL_Y0 + self.style.FRAME_CONTROL_BTN_CALC_DELTA_Y)


def calculate_refrigeration_cycle(refrigerant: str,
                                  temp_evap: Quantity,
                                  temp_cond: Quantity,
                                  superheat: Quantity,
                                  subcooling: Quantity,
                                  isentropic_efficiency: float = PhysicsConfig.DEFAULT_ISENTROPIC_EFFICIENCY
                                  ) -> dict:
    """
    Расчет полного парокомпрессионного холодильного цикла.
    Returns:
        dict: 4 точки цикла, содержащие основные термодинамические параметры.
    """

    try:

        # Конвертация температур в Кельвины для CoolProp
        T_evap_K = temp_evap.m + 273.15
        T_cond_K = temp_cond.m + 273.15

        # ТОЧКА 1: Всасывание перед компрессором
        P_evap = CP.PropsSI('P', 'T', T_evap_K, 'Q', 1, refrigerant)
        T1 = T_evap_K + superheat.m
        h1 = CP.PropsSI('H', 'T', T1, 'P', P_evap, refrigerant)
        s1 = CP.PropsSI('S', 'T', T1, 'P', P_evap, refrigerant)
        rho1 = CP.PropsSI('D', 'T', T1, 'P', P_evap, refrigerant)

        # ТОЧКА 2s: Нагнетание после компрессора (изоэнтропное сжатие - идеальный случай)
        P_cond = CP.PropsSI('P', 'T', T_cond_K, 'Q', 0, refrigerant)
        h2s = CP.PropsSI('H', 'P', P_cond, 'S', s1, refrigerant)
        T2s = CP.PropsSI('T', 'P', P_cond, 'S', s1, refrigerant)

        # ТОЧКА 2: Нагнетание компрессора (реальное сжатие с учетом КПД)
        h2 = h1 + (h2s - h1) / isentropic_efficiency
        T2 = CP.PropsSI('T', 'P', P_cond, 'H', h2, refrigerant)
        s2 = CP.PropsSI('S', 'P', P_cond, 'H', h2, refrigerant)
        rho2 = CP.PropsSI('D', 'P', P_cond, 'H', h2, refrigerant)

        # ТОЧКА 3: Выход конденсатора
        T3 = T_cond_K - subcooling.m
        h3 = CP.PropsSI('H', 'T', T3, 'P', P_cond, refrigerant)
        s3 = CP.PropsSI('S', 'T', T3, 'P', P_cond, refrigerant)
        rho3 = CP.PropsSI('D', 'T', T3, 'P', P_cond, refrigerant)

        # ТОЧКА 4: Выход дроссельного устройства
        h4 = h3
        T4 = CP.PropsSI('T', 'P', P_evap, 'H', h4, refrigerant)
        x4 = CP.PropsSI('Q', 'P', P_evap, 'H', h4, refrigerant)
        s4 = CP.PropsSI('S', 'P', P_evap, 'H', h4, refrigerant)
        rho4 = CP.PropsSI('D', 'P', P_evap, 'H', h4, refrigerant)

        # Формирование словаря с точками
        cycle_points = {
            'Point_1': {
                'description': '(всасывание перед компрессором)',
                'T': (T1 - 273.15) * ureg.grad,
                'P': P_evap / 100000  * ureg.bar,
                'h': (h1 / 1000) * ureg.kJ / ureg.kg,
                's': s1 * ureg.J / (ureg.kg * ureg.grad),
                'rho': rho1 * ureg.kg / ureg.m**3,
            },
            'Point_2': {
                'description': '(нагнетание после компрессора)',
                'T': (T2 - 273.15) * ureg.grad,
                'P': P_cond / 100000  * ureg.bar,
                'h': h2 / 1000 * ureg.kJ / ureg.kg,
                's': s2 * ureg.J / (ureg.kg * ureg.grad),
                'rho': rho2 * ureg.kg / ureg.m**3,
            },
            'Point_3': {
                'description': '(выход конденсатора)',
                'T': (T3 - 273.15) * ureg.grad,
                'P': P_cond / 100000  * ureg.bar,
                'h': h3 / 1000 * ureg.kJ / ureg.kg,
                's': s3 * ureg.J / (ureg.kg * ureg.grad),
                'rho': rho3 * ureg.kg / ureg.m**3,
            },
            'Point_4': {
                'description': '(выход дроссельного устройства)',
                'T': (T4 - 273.15)  * ureg.grad,
                'P': P_evap  / 100000  * ureg.bar,
                'h': h4 / 1000 * ureg.kJ / ureg.kg,
                's': s4 * ureg.J / (ureg.kg * ureg.grad),
                'rho': rho4 * ureg.kg / ureg.m**3,
            },
        }
        return cycle_points

    except Exception as error:
        print(f"Ошибка при расчете цикла ПКХМ: {error}")
        error_str = f"Ошибка при расчете цикла ПКХМ:\n{error}"
        GUI_mistakes().show_mistake(error_str)
        return {}

def calculate_compressor(cycle_points: dict,
                         cooling_capacity: Quantity,
                         efficiency: float = PhysicsConfig.DEFAULT_COMPRESSOR_EFFICIENCY) -> dict:
    """
    Расчет параметров компрессора.
    Returns:
        dict: параметры компрессора
    """

    h_1 = cycle_points['Point_1']['h']
    h_2 = cycle_points['Point_2']['h']
    h_3 = cycle_points['Point_3']['h']
    rho_suction = cycle_points['Point_1']['rho']

    #Расчет массового и объемного расхода хладагента в КМ
    refrigerant_mass_flow = ( cooling_capacity / (h_1 - h_3) ).to(ureg.kg / ureg.s)
    refrigerant_volume_flow = ( refrigerant_mass_flow / rho_suction ).to(ureg.m ** 3 / ureg.h )

    # Расчет энергопотреблений компрессора: мощность, сила тока, коэффициент COP
    power = ( refrigerant_mass_flow * (h_2 - h_1) / efficiency ).to(ureg.kW)
    current = ( power / ( 380 * ureg.volt * 0.8 * sqrt(3) ) ).to(ureg.A)
    COP = cooling_capacity / power

    compressor_parameters = {
        'description': 'Параметры компрессора:',
        'power': power,
        'current': current,
        'COP': COP,
        'volumetric_flow': refrigerant_volume_flow,
        'mass_flow': refrigerant_mass_flow
    }
    return compressor_parameters


def calculate_condenser(compressor_parameters: dict,
                          cooling_capacity: Quantity,
                          temp_outside: Quantity,
                          temp_cond: Quantity,
                          delta_temp: Quantity,
                          delta_pressure: Quantity = PhysicsConfig.DEFAULT_CONDENSER_DELTA_P) ->dict:
    """
    Расчет параметров конденсатора.
    Returns:
        dict: параметры конденсатора
    """

    # Расчет температуры воздуха после конденсатора
    temp_after_cond = temp_outside + delta_temp
    temp_after_cond = temp_cond_correctness_check(temp_after_cond, temp_cond)

    # Теплота сбрасываемая в конденсаторе = холодильная мощность + мощность компрессора
    amount_of_heat_cond = cooling_capacity + compressor_parameters['power']

    #Расчет объемного и массового расхода воздуха
    mass_flow_cond, volumetric_air_flow_cond = (
        calculate_heat_balance_equation(amount_of_heat_cond, temp_outside, temp_after_cond))

    #Расчет энергопотребления вентилятора: мощность и ток
    power, current = calculate_fan_power(volumetric_air_flow_cond, delta_pressure)

    condenser_parameters = {
        'description': 'Параметры конденсатора:',
        'heat of condensation': amount_of_heat_cond,
        'temp outside': temp_outside,
        'temp after cond': temp_after_cond,
        'power': power,
        'current': current,
        'volumetric_flow': volumetric_air_flow_cond,
        'mass_flow': mass_flow_cond,
        'delta_temp': delta_temp,
        'delta_pressure': delta_pressure
    }
    return condenser_parameters

def calculate_supply(temp_hot: Quantity,
                     temp_cold: Quantity,
                     cooling_capacity: Quantity,
                     delta_pressure: Quantity = PhysicsConfig.DEFAULT_SUPPLY_DELTA_P) -> dict:
    """
    Расчет параметров приточной системы
    Returns:
        dict: параметры конденсатора
    """

    # Расчет объемного и массового расхода воздуха
    mass_flow_supply, volumetric_air_flow_supply = (
        calculate_heat_balance_equation(cooling_capacity, temp_hot, temp_cold ))

    # Расчет энергопотребления вентилятора: мощность и ток
    power, current = calculate_fan_power(volumetric_air_flow_supply, delta_pressure)

    supply_parameters = {
        'description': 'Параметры приточной системы:',
        'heat of cooling': cooling_capacity,
        'temp before HE': temp_hot,
        'power': power,
        'current': current,
        'volumetric_flow': volumetric_air_flow_supply,
        'mass_flow': mass_flow_supply,
        'delta_pressure': delta_pressure
    }
    return supply_parameters

def calculate_fan_power(volume_flow: Quantity,
                        pressure_drop: Quantity,
                        kpd_fan: float = PhysicsConfig.DEFAULT_FAN_EFFICIENCY
                        ) -> tuple[Quantity, Quantity]:
    """
    Расчет мощности и силы тока вентилятора.
    Returns:
        tuple: (мощность [кВт], ток [А])
    """

    # P [кВт] = V * d_p / КПД
    power = (volume_flow * pressure_drop / kpd_fan).to(ureg.kW)
    #I [A] = P / (380В * 0.77 * sqrt(3)) )
    current = (power / (380 * ureg.volt * 0.77 * sqrt(3))).to(ureg.A)

    return power, current

def calculate_heat_balance_equation(amount_of_heat: Quantity = None,
                                    temp_1: Quantity = None,
                                    temp_2: Quantity = None,
                                    mass_flow: Quantity = None,
                                    substance: str = 'air',
                                    density: Quantity = PhysicsConfig.AIR_DENSITY
                                    ) -> Quantity:
    """
    Решает тепловое уравнение баланса, находя недостающую переменную
    через остальные известные величины. Возвращает её.
    Q [кВт] = G * c * (temp_1 - temp_2)
    """

    # Проверка рода вещества, иначе меняем теплоемкость (с) и плотность (rho)
    if substance == 'air':
        heat_capacity = PhysicsConfig.HEAT_CAPACITY_OF_AIR
    elif substance == 'water':
        heat_capacity = PhysicsConfig.HEAT_CAPACITY_OF_WATER
        density = PhysicsConfig.WATER_DENSITY
    else:
        heat_capacity = get_user_string_input('теплоемкость вещества') * ureg.kJ / (ureg.kg * ureg.grad)
        density = get_user_string_input('плотность вещества') * ureg.kg / ureg.m ** 3

    # Нахождение температуры (temp_1 или temp_2)
    if ((temp_1 is not None or temp_2 is not None) and
            amount_of_heat is not None and mass_flow is not None):
        if temp_1 is None:
            temp_1, temp_2 = temp_2, temp_1
        temp = temp_1 - amount_of_heat / (heat_capacity * mass_flow )
        return temp

    # Нахождение количества теплоты (Q)
    elif (temp_1 is not None and temp_2 is not None and
          mass_flow is not None):
        amount_of_heat = (
            (mass_flow * heat_capacity * abs(temp_1 - temp_2)).to(ureg.kW))
        return amount_of_heat

    # Нахождение массового расхода (G)
    elif (temp_1 is not None and temp_2 is not None and
          amount_of_heat is not None):
        delta_temp = abs(temp_1 - temp_2)
        mass_flow = (
            (amount_of_heat / (heat_capacity * delta_temp)).to(ureg.kg / ureg.hour))
        volumetric_flow = (mass_flow / density).to(ureg.m ** 3 / ureg.hour)
        return mass_flow, volumetric_flow

    return None

def calculate_heat_balance_equation_by_I(amount_of_heat: Quantity = None,
                                         enthalpy_hot: Quantity = None,
                                         enthalpy_cold: Quantity = None,
                                         mass_flow: Quantity = None
                                         ) ->  Quantity:
    """
    Решает энтальпийное уравнение баланса, находя недостающую переменную
    через остальные известные величины. Возвращает её.
    Q [кВт] = G * (i_hot - i_cold)
    """

    # Нахождение количества теплоты (Q)
    if (enthalpy_hot is not None and enthalpy_cold is not None and
            mass_flow is not None):
        amount_of_heat = mass_flow * (enthalpy_hot - enthalpy_cold)
        return amount_of_heat.to(ureg.kW)

    # Нахождение энтальпии (i_hot)
    if (amount_of_heat is not None and enthalpy_cold is not None and
            mass_flow is not None):
        enthalpy_hot = amount_of_heat / mass_flow + enthalpy_cold
        return enthalpy_hot.to(ureg.kJ / ureg.kg)

    # Нахождение энтальпии (i_cold)
    if (amount_of_heat is not None and enthalpy_hot is not None and
            mass_flow is not None):
        enthalpy_cold = enthalpy_hot - amount_of_heat / mass_flow
        return enthalpy_cold.to(ureg.kJ / ureg.kg)

    return None

def calculate_cooling_point_after_HE(name: str,
                                     point_hot: AirStatePoint,
                                     point_evap_HE: AirStatePoint,
                                     enthalpy_middle: Quantity) -> AirStatePoint:
    """
    Считает точку охлаждения в ТО и возвращает её.
    Принцип - нахождение точки смешения горячего входящего воздуха с
    холодным воздухам на поверхности труб и получение "серединной" точки.
    d_середина = d_hot - (d_гор - d_кип) * (i_гор - i_середина) / (i_гор - i_кип)
    """

    d_hot = point_hot.absolute_humidity
    d_evap = point_evap_HE.absolute_humidity
    i_hot = point_hot.enthalpy
    i_cold = enthalpy_middle
    i_evap = point_evap_HE.enthalpy

    #Расчет абсолютной влажности холодной точки (выход из ТО)
    d_cold = d_hot - (d_hot - d_evap) * (i_hot - i_cold ) / (i_hot - i_evap)
    #Нахождение холодной точки по влагосодержанию (d) и энтальпии (i)
    point_cold = AirStatePoint(name = name, absolute_humidity = d_cold,
                               enthalpy = i_cold)

    return point_cold

def temp_cond_correctness_check(temp_after_cond: Quantity,
                                t_cond: Quantity) -> Quantity:
    """
    Проверяет корректность температуры воздуха после конденсатора.
    Она не может быть меньше/равна самой температуре конденсации.
    Returns:
        корректная температура воздуха после конденсатора
    """

    if temp_after_cond > t_cond:
        print('Указана слишком большая дельта температур для конденсатора!')
        print('temp_after_cond= ',temp_after_cond, ', t_cond= ',t_cond)
        temp_after_cond = t_cond
        return temp_after_cond

    return temp_after_cond

def get_technical_task() -> tuple[Quantity, Quantity]:
    """
    Получает от пользователя и возвращает значения для расчета ХМ.
    Returns:
        tuple: (холодильная мощность, температура на выходе из ХМ)
    """

    cooling_power = get_user_float_input('Холодильная мощность: ')
    temp_cold = get_user_float_input('Температура на выходе: ')
    return cooling_power, temp_cold

def get_refrigeration_cycle_parameters() -> tuple[str, Quantity, Quantity, Quantity]:
    """
    Получает от пользователя и возвращает значения для расчета цикла ПКХМ.
    Returns:
        tuple: (тип хладагента, температура кипения, перегрев, переохлаждение)
    """

    #Самостоятельный ввод
    refrigerant = get_user_string_input('Хладагент')
    temp_evap = get_user_float_input('temp_evap') * ureg.grad
    superheat = get_user_float_input('superheat') * ureg.grad
    subcooling = get_user_float_input('subcooling') * ureg.grad

    return refrigerant, temp_evap, superheat, subcooling

def get_user_string_input(name: str) -> str:
    """
    Запрашивает от пользователя значение в строчном формате без
    паразитных символов до тех пор, пока тот не введет корректное.
    """
    while True:
        try:
            res_txt = input(f'Введите {name}: ')
            if res_txt in '!/=+@#$%&`~?':
                raise SyntaxError
            break
        except:
            print('Введен некорректный формат!')
    return res_txt

def get_user_float_input(name: str) -> float:
    """
        Запрашивает от пользователя значение в float-формате
        до тех пор, пока тот не введет корректное.
    """
    while True:
        try:
            res_float = float(input(f' {name}: '))
            break
        except:
            print('Введен некорректный формат!')
    return res_float

def get_basic_parameters_string(results: CalculationResult) -> str:
    """Выводит основную информацию системы"""
    lines = []
    lines.append('=' * StyleConfig.NUM_OF_EQUALS)
    lines.append("ОБЩИЕ ПАРАМЕТРЫ СИСТЕМЫ")
    lines.append('-' * StyleConfig.NUM_OF_DASHES)
    lines.append(f'Полная холодильная мощность:   {results.cooling_capacity:7.2f~P}')
    lines.append(f'Явная холодильная мощность:    {results.sensible_capacity:7.2f~P}')
    lines.append(f'Скрытая холодильная мощность:  {results.latent_capacity:7.2f~P}')
    lines.append('-' * StyleConfig.NUM_OF_DASHES)
    lines.append(f'Хладагент:                       {results.refrigerant}')
    lines.append(f'Температура кипения:           {results.temp_evap:7.2f~P}')
    lines.append(f'Температура конденсации:       {results.temp_cond:7.2f~P}')
    lines.append(f'Температура перегрева:         {results.superheat:7.2f~P}')
    lines.append(f'Температура переохлаждения:    {results.subcooling:7.2f~P}')

    return '\n'.join(lines) + '\n'

def get_cycle_points_string(cycle_points: dict) -> str:
    """Выводит информацию о точках цикла ПКХМ"""
    lines = []
    lines.append('=' * StyleConfig.NUM_OF_EQUALS)
    lines.append("ПАРАМЕТРЫ ЦИКЛА ПКХМ")
    for point_name, point_data in cycle_points.items():
        lines.append('-' * StyleConfig.NUM_OF_DASHES)
        # Выводим описание точки
        lines.append(f"{point_name}: {point_data.get('description', 'Unknown point')}")

        for param_name, param_value in point_data.items():
            if param_name != 'description' and param_name != 's' :
                try:
                    lines.append(f'{param_name:30} {param_value:.2f~P}')
                # Отработает если у точки будет параметр другого формата
                except:
                    lines.append(f'{param_name:30} {param_value}')
    return '\n'.join(lines)


def get_parameters_of_system(systems: dict) -> str:
    """Выводит информацию об параметрах одной Системы
    (компрессор / конденсатор / испаритель и т.д)"""
    lines = []
    lines.append('=' * StyleConfig.NUM_OF_EQUALS)
    lines.append("ПАРАМЕТРЫ КОМПОНЕНТОВ СИСТЕМЫ")
    for system in systems.values():
        try:
            lines.append('-' * StyleConfig.NUM_OF_DASHES)
            lines.append(system.get('description', 'Unknown System'))

            for param_name, param_value in system.items():
                if param_name != 'description':
                    try:
                        lines.append(f'{param_name:<20} {param_value:>15.2f~P}')
                    # Отработает если у точки будет параметр другого формата
                    except:
                        lines.append(f'{param_name:20} {param_value}')
        except Exception as error:
            print(f"Ошибка при выводе данных системы {system}: {error}")
    return '\n'.join(lines) +'\n'

def get_export_settings() -> tuple[str, str]:
    """Получает настройки экспорта от пользователя"""

    type_of_import = input('Введите формат данных, в которые будет производиться экспорт:'
                            'txt/pdf/excel. Либо знак "-", если экспорт не нужен: \n')
    if type_of_import == '-':
        return None, None
    file_name = input("Введите имя файла: \n")

    return type_of_import, file_name

def export_data(results: CalculationResult, format_type: str, filename: str) -> bool:
    """Экспорт данных в указанный формат"""
    if format_type == 'txt':
        return export_to_txt(results, filename)
    return False

def export_to_txt(results: CalculationResult, filename: str):
    """Экспорт данных из расчета в txt-файл"""

    try:
        print('Началась загрузка данных')

        #Создается папка в текущей директории если нет
        export_dir = 'export_results'
        os.makedirs(export_dir,exist_ok = True)

        #first_part_of_name = r'C:\Users\crazy\PyCharmMiscProject\The_selection_program\import_data\\'
       # last_part_of_name = '.txt'
        #full_name = first_part_of_name + name  + last_part_of_name
        full_path = os.path.join(export_dir, f"{filename}.txt")
        print(full_path)

        with open(full_path,'w+t', encoding = 'utf-8') as file:
            file.write(get_basic_parameters_string(results))
            file.write(get_parameters_of_system(results.systems))
            file.write(AirStateIO.get_string_info(results.state_points))
            file.write(get_cycle_points_string(results.cycle_points))

        print(f'Файл успешно сохранен: {full_path}')
        return True

    except Exception as error:
        print(f'Ошибка при экспорте в txt-файл: {error}')
        error_str = f'Ошибка при экспорте в txt-файл:\n{error}'
        GUI_mistakes().show_mistake(error_str)
        return False


def calculate_cooling_machine(input_data, callback):
    """Основной расчет холодильной машины"""

    # Задаем начальные параметры системы.
    # Соединяем данные из GUI с переменными из основной программы.
    cooling_capacity = input_data['cooling_capacity'] * ureg.kW
    temp_cold = input_data['temp_cold'] * ureg.grad
    temp_hot = input_data['temp_hot'] * ureg.grad
    relative_humidity_hot = input_data['relative_humidity_hot'] * ureg.dimensionless
    temp_outside = input_data['temp_outside'] * ureg.grad
    relative_humidity_outside = input_data['relative_humidity_outside'] * ureg.dimensionless
    refrigerant =input_data['refrigerant']
    temp_evap = input_data['temp_evap'] * ureg.grad
    superheat = input_data['superheat'] * ureg.grad
    subcooling = input_data['subcooling'] * ureg.grad
    delta_temp_cond = input_data['delta_temp_cond'] * ureg.grad

    # Задаем параметры системы на входе в кондиционер - горячий коридор (точка 1)
    point_1 = AirStatePoint(name = 'Point_1 (вход в кондиционер)',
                            temp = temp_hot,
                            relative_humidity = relative_humidity_hot)

    # Расчет точки росы входящего воздуха
    point_1_dew_point = AirStatePoint(name='point_1_dew_point (точка росы)',
                                      absolute_humidity=point_1.absolute_humidity,
                                      relative_humidity=1)

    # Задаем параметры системы наружного(уличного) воздуха
    point_outside_air = AirStatePoint(name = 'Point_outside_air (наружный воздух)',
                            temp = temp_outside,
                            relative_humidity = relative_humidity_outside)

    # Температурный напор между t_окр.ср и t_конд
    temp_cond = point_outside_air.temp + delta_temp_cond

    # Расчет точек цикла ПКХМ
    cycle_points = calculate_refrigeration_cycle(refrigerant, temp_evap,
                                                 temp_cond, superheat, subcooling)

    # Расчет параметров работы Компрессора
    compressor_parameters = calculate_compressor(cycle_points, cooling_capacity)

    # Расчет параметров работы Конденсатора
    condenser_parameters = calculate_condenser(compressor_parameters, cooling_capacity,
                                                 point_outside_air.temp, temp_cond,
                                                 delta_temp_cond)

    # Расчет параметров работы Приточной системы
    supply_parameters = calculate_supply(point_1.temp, temp_cold, cooling_capacity)

    # Температура на поверхности ТО на 4 °C больше температуры кипения
    surface_temp_heat_exchanger = temp_evap + 4 * ureg.grad
    point_surface_temp_HE = AirStatePoint(name='point_surface_temp_HE',
                                          temp=surface_temp_heat_exchanger,
                                          relative_humidity=1.00 * ureg.dimensionless)

    # Изначально любой воздух считается влажным. Т.е его точка росы больше температуры кипения
    dry_air = False

    # Точка росы воздуха на поверхности ТО не может быть больше точки росы входящего воздуха
    if point_surface_temp_HE.absolute_humidity > point_1.absolute_humidity:
        del point_surface_temp_HE
        point_surface_temp_HE = AirStatePoint(name='point_surface_temp_HE',
                                              temp=surface_temp_heat_exchanger,
                                              absolute_humidity=point_1.absolute_humidity)
        # Воздух считается сухим, так как его точка росы меньше температуры кипения
        dry_air = True

    # Расчет параметров воздуха после охлаждения (выход из кондиционера, точка 2)
    enthalpy_of_point_2 = (
        calculate_heat_balance_equation_by_I(cooling_capacity, point_1.enthalpy,
                                             mass_flow=supply_parameters['mass_flow']))
    point_2 = (
        calculate_cooling_point_after_HE('Point_2 (выход из кондиционера)', point_1,
                                         point_surface_temp_HE, enthalpy_of_point_2, ))

    # Создание словаря со значениями всех состояний воздуха в системе
    state_points = {'point_1': point_1,
                    'point_2': point_2 }

    # Создание словаря с системами из которых состоит холодильная машина
    systems = {'compressor_parameters': compressor_parameters,
               'condenser_parameters': condenser_parameters,
               'supply_parameters': supply_parameters}

    # Расчет скрытой(latent) и явной(sensible) теплоты охлаждения
    if dry_air:
        sensible_capacity = cooling_capacity
    else:
        sensible_capacity = \
            calculate_heat_balance_equation(temp_1=point_1.temp,
                                            temp_2=point_2.temp,
                                            mass_flow=supply_parameters['mass_flow'])
    latent_capacity = cooling_capacity - sensible_capacity

    # Результаты расчёта
    results = CalculationResult(
        cooling_capacity=cooling_capacity,
        sensible_capacity=sensible_capacity,
        latent_capacity=latent_capacity,
        refrigerant=refrigerant,
        temp_evap=temp_evap,
        temp_cond=temp_cond,
        superheat=superheat,
        subcooling=subcooling,
        cycle_points=cycle_points,
        systems=systems,
        state_points=state_points)

    # Вывод: основных параметров, точек цикла ПКХМ, характеристик систем кондиционера
    print(get_basic_parameters_string(results))
    print(get_parameters_of_system(results.systems))
    # Вывод параметров точек воздуха: горячий, наружный, холодный, т.росы, т. на поверхности ТО
    print(AirStateIO.get_string_info(results.state_points))
    print(get_cycle_points_string(results.cycle_points))

    sleep(0.1)
    # Передача результатов расчёта в GUI-интерфейс
    if callback:
        callback(results)

    return results


def main():
    """Основная функция программы."""

    # GUI-интерфейс
    gui = ACCalculatorGUI()
    gui.run()

if __name__ == '__main__':
    main()