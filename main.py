# Importando

from machine import Pin, ADC, PWM, time_pulse_us  # Pin = controla os pinos | ADC = lê tensão como número | PWM = sinal do buzzer | time_pulse_us = mede o tempo do eco
from time import sleep_ms, sleep_us, ticks_ms, ticks_diff  # pausas em ms e µs | relógio do ESP32 (ms) | diferença entre dois instantes

# Hardware 
pinos_trig_sensores = [Pin(5, Pin.OUT), Pin(19, Pin.OUT)]  # TRIG (saídas) dos sensores: índice 0 = sensor A (pino 5), índice 1 = sensor B (pino 19)
pinos_echo_sensores = [Pin(18, Pin.IN), Pin(4, Pin.IN)]  # ECHO (entradas) dos sensores: A = pino 18, B = pino 4
sensor_luz_ldr = ADC(Pin(34))  # sensor de luz no pino 34; o ADC converte a tensão (analógica) em número (digital)
sensor_luz_ldr.atten(ADC.ATTN_11DB)  # atenuação de 11 dB: permite ler tensões até cerca de 3,3 V sem estourar
leds_postes = [Pin(numero_do_pino, Pin.OUT) for numero_do_pino in (13, 14, 27, 26, 25, 33, 32, 23)]  # cria os 8 LEDs (postes 1 a 8) como saídas, na ordem dos pinos
buzzer_alerta = PWM(Pin(15), freq=2000)  # buzzer no pino 15, sinal PWM de 2 kHz
buzzer_alerta.duty_u16(0)  # força 0 = buzzer começa desligado

# Limites 
numero_de_postes = len(leds_postes)       # número de postes
distancia_limite_carro_cm = 100        # cm: abaixo disso há carro
luminosidade_limite_escuro_pct = 30         # %: abaixo disso é noite
luminosidade_limite_claro_pct = 40          # %: acima disso é dia (histerese)
tamanho_janela_postes = 6          # poste atual + 5 à frente
tempo_avanco_poste_ms = 500      # tempo para a luz avançar 1 poste
tempo_sem_carro_encerra_ms = 5000   # sem carro por 5 s -> o trajeto termina (os LEDs apagam pelo próprio tempo de 5 s, ver tempo_apagar_apos_passar_ms)
tempo_apagar_apos_passar_ms = 5000     # cada poste só apaga 5 s depois que o carro passou por ele
max_leituras_invalidas_seguidas = 5      # leituras inválidas seguidas = sensor com falha

#  Estado
historico_distancias_cm = [[], []]     # últimas leituras válidas de cada sensor
leituras_invalidas_seguidas = [0, 0]  # leituras inválidas seguidas de cada sensor (índice 0 = A, índice 1 = B)
esta_escuro = True  # True = é noite; começa assumindo que é noite
sentido_do_carro = 0         # 0 = parado, 1 = A->B, -1 = B->A
posicao_frente_janela = 0  # onde está a frente da janela de luz (índice do LED: 0 a 7)
instante_ultimo_avanco_ms = 0  # instante (em ms) do último avanço da luz
instante_ultima_deteccao_ms = 0  # instante (em ms) da última vez que um carro foi detectado
trajeto_travado = False  # True = trajeto acabou e o carro ainda está sobre o sensor (impede reiniciar)
instante_apagar_cada_led_ms = [0] * numero_de_postes  # instante (em ms) em que cada LED deve apagar; 0 = já está apagado


def ler_sensores():  # 1. LEITURA: devolve os valores brutos dos sensores
    tempos_eco_us = []  # lista que vai guardar o tempo do eco de cada sensor (em µs)
    for indice_sensor in range(2):  # repete para o sensor 0 (A) e o sensor 1 (B), um de cada vez
        pinos_trig_sensores[indice_sensor].value(1)  # liga o TRIG...
        sleep_us(10)  # ...por 10 microssegundos (dispara o pulso ultrassônico)
        pinos_trig_sensores[indice_sensor].value(0)  # desliga o TRIG
        tempos_eco_us.append(time_pulse_us(pinos_echo_sensores[indice_sensor], 1, 30000))  # mede por quanto tempo o ECHO fica ligado (ida e volta do som); limite de 30 ms
        sleep_ms(30)  # espera 30 ms para o eco anterior sumir antes de medir o próximo sensor
    return tempos_eco_us, sensor_luz_ldr.read()  # devolve os dois tempos (µs) e o valor do ADC do LDR (0 a 4095)


def tratar(tempos_eco_us, valor_adc_ldr):  # 2. TRATAMENTO: transforma o dado bruto em dado confiável
    distancias_cm = []  # lista com a distância final (cm) de cada sensor
    for indice_sensor in range(2):  # repete para cada sensor
        # converte o tempo do eco em cm: x 0,0343 (velocidade do som em cm/µs) e / 2 (o som vai e volta); sem eco = 0
        distancia_cm = tempos_eco_us[indice_sensor] * 0.0343 / 2 if tempos_eco_us[indice_sensor] > 0 else 0   # µs -> cm
        if 2 <= distancia_cm <= 410:                                    # faixa válida (400 cm + folga)
            historico_distancias_cm[indice_sensor] = (historico_distancias_cm[indice_sensor] + [distancia_cm])[-3:]  # guarda a leitura e mantém só as 3 últimas válidas
            leituras_invalidas_seguidas[indice_sensor] = 0  # leitura válida: zera o contador de falhas seguidas
        else:  # leitura sem eco ou fora da faixa
            leituras_invalidas_seguidas[indice_sensor] += 1  # soma 1 ao contador de falhas seguidas
        if leituras_invalidas_seguidas[indice_sensor] >= max_leituras_invalidas_seguidas:  # 5 falhas seguidas?
            historico_distancias_cm[indice_sensor] = []  # sensor com defeito: apaga o histórico
        distancias_cm.append(sum(historico_distancias_cm[indice_sensor]) / len(historico_distancias_cm[indice_sensor]) if historico_distancias_cm[indice_sensor] else None)  # distância final = média do histórico (ou None se não há leitura válida)
    luminosidade_pct = 100 - valor_adc_ldr * 100 / 4095                             # ADC -> % (LDR invertido)
    return distancias_cm, luminosidade_pct  # devolve as distâncias (cm) e a luminosidade (%)


def interpretar(distancias_cm, luminosidade_pct):  # 3. INTERPRETAÇÃO: dá significado aos dados (é noite? há carro?)

    global esta_escuro  # permite alterar a variável esta_escuro, que está fora da função
    if luminosidade_pct < luminosidade_limite_escuro_pct:  # luminosidade abaixo de 30%
        esta_escuro = True  # é noite
    elif luminosidade_pct > luminosidade_limite_claro_pct:  # luminosidade acima de 40%
        esta_escuro = False  # é dia
    # entre 30% e 40% nada muda: mantém o estado anterior (histerese)
    return [distancia_cm is not None and distancia_cm < distancia_limite_carro_cm for distancia_cm in distancias_cm]  # para cada sensor: True se há distância válida abaixo de 100 cm (carro)


def leds_acesos(instante_atual_ms):  # devolve a lista dos LEDs que ainda devem ficar acesos (1) ou já podem apagar (0)
    return [1 if ticks_diff(instante_apagar_cada_led_ms[indice_led], instante_atual_ms) > 0 else 0 for indice_led in range(numero_de_postes)]  # 1 = o instante de apagar ainda não chegou; 0 = já passou


def decidir(carro_detectado, instante_atual_ms):  # 4. DECISÃO: escolhe o estado do sistema e quais LEDs acendem
    global sentido_do_carro, posicao_frente_janela, instante_ultimo_avanco_ms, instante_ultima_deteccao_ms, trajeto_travado, instante_apagar_cada_led_ms  # permite alterar estas variáveis (que estão fora da função)

    if leituras_invalidas_seguidas[0] >= max_leituras_invalidas_seguidas or leituras_invalidas_seguidas[1] >= max_leituras_invalidas_seguidas:  # regra de maior prioridade: algum sensor com 5 falhas seguidas?
        return "Falha", [1] * numero_de_postes, True  # estado Falha | todos os LEDs acesos | buzzer ligado (segurança: na dúvida, via iluminada)

    if not carro_detectado[0] and not carro_detectado[1]:  # nenhum sensor detecta carro?
        trajeto_travado = False  # o carro saiu dos sensores: libera para aceitar um novo carro

    if carro_detectado[0] or carro_detectado[1]:  # algum sensor detecta carro?
        instante_ultima_deteccao_ms = instante_atual_ms  # anota quando o carro foi detectado pela última vez
        if sentido_do_carro == 0 and not trajeto_travado:  # ainda não há trajeto em andamento e não está travado?
            sentido_do_carro = 1 if carro_detectado[0] else -1  # quem detecta primeiro define o sentido (sensor 1 = A->B, sensor 2 = B->A)
            posicao_frente_janela = 0 if sentido_do_carro == 1 else numero_de_postes - 1  # a luz começa no primeiro poste (A->B) ou no último (B->A)
            instante_ultimo_avanco_ms = instante_atual_ms  # anota o início para contar os 500 ms do primeiro avanço

    if sentido_do_carro != 0 and ticks_diff(instante_atual_ms, instante_ultima_deteccao_ms) > tempo_sem_carro_encerra_ms:  # há trajeto, mas passaram mais de 5 s sem detectar carro?
        sentido_do_carro = 0  # o trajeto termina

    if sentido_do_carro == 0:  # não há trajeto em andamento
        return "Espera", leds_acesos(instante_atual_ms), False  # estado Espera | LEDs que ainda esperam os 5 s para apagar | buzzer desligado
    if not esta_escuro:  # há trajeto, mas é dia
        instante_apagar_cada_led_ms = [0] * numero_de_postes  # é dia, então nenhum LED deve ficar aceso
        return "Dia", [0] * numero_de_postes, False  # estado Dia | todos apagados | buzzer desligado

    if ticks_diff(instante_atual_ms, instante_ultimo_avanco_ms) >= tempo_avanco_poste_ms:  # já passaram 500 ms desde o último avanço?
        instante_ultimo_avanco_ms = instante_atual_ms  # anota o instante deste avanço
        if 0 <= posicao_frente_janela + sentido_do_carro < numero_de_postes:  # existe um próximo poste nessa direção?
            posicao_frente_janela += sentido_do_carro  # avança a frente da janela 1 poste (+1 em A->B, -1 em B->A)
        else:  # não há próximo poste: a luz chegou ao fim
            sentido_do_carro = 0  # encerra o trajeto
            trajeto_travado = True  # trava: o mesmo carro não reinicia o trajeto enquanto estiver sobre o sensor
            return "Fim", leds_acesos(instante_atual_ms), False  # estado Fim | os LEDs ainda acesos esperam os seus 5 s para apagar | buzzer desligado

    for deslocamento_a_frente in range(tamanho_janela_postes):  # repete 6 vezes (deslocamento 0 a 5)
        indice_poste = posicao_frente_janela + sentido_do_carro * deslocamento_a_frente  # índice do poste: o atual (deslocamento 0) e os 5 à frente (1 a 5)
        if 0 <= indice_poste < numero_de_postes:  # só vale se o poste existe (não passa das pontas)
            instante_apagar_cada_led_ms[indice_poste] = instante_atual_ms + tempo_apagar_apos_passar_ms  # este poste fica aceso por mais 5 s; enquanto está na janela o prazo é renovado, e depois que o carro passa ele apaga em 5 s
    return "Iluminando", leds_acesos(instante_atual_ms), False  # estado Iluminando | LEDs da janela + os que ainda esperam os 5 s | buzzer desligado


def atuar(leds_para_ligar, buzzer_deve_apitar, instante_atual_ms):  # 5. ATUAÇÃO: executa a decisão nas saídas (LEDs e buzzer)
    for indice_led in range(numero_de_postes):  # para cada um dos 8 LEDs
        leds_postes[indice_led].value(leds_para_ligar[indice_led])  # liga (1) ou desliga (0) conforme a lista decidida
    buzzer_alerta.duty_u16(32768 if buzzer_deve_apitar and (instante_atual_ms // 300) % 2 == 0 else 0)  # se é para apitar, alterna 300 ms ligado / 300 ms desligado (32768 = 50% da força); senão, silêncio


contador_de_ciclos = 0  # contador de ciclos (para imprimir só de vez em quando)
while True:  # repete para sempre
    instante_atual_ms = ticks_ms()  # lê o relógio do ESP32 (ms desde que ligou)
    tempos_eco_us, valor_adc_ldr = ler_sensores()  # 1. lê os sensores (valores brutos)
    distancias_cm, luminosidade_pct = tratar(tempos_eco_us, valor_adc_ldr)  # 2. converte e limpa os dados
    carro_detectado = interpretar(distancias_cm, luminosidade_pct)  # 3. descobre se há carro em cada sensor e se é noite
    estado_do_sistema, leds_para_ligar, buzzer_deve_apitar = decidir(carro_detectado, instante_atual_ms)  # 4. decide o estado, os LEDs e o buzzer
    atuar(leds_para_ligar, buzzer_deve_apitar, instante_atual_ms)  # 5. liga ou desliga LEDs e buzzer

    contador_de_ciclos += 1  # conta mais um ciclo
    if contador_de_ciclos % 5 == 0:  # a cada 5 ciclos imprime no monitor serial
        print("[LEITURA]   eco1=%d eco2=%d adc=%d" % (tempos_eco_us[0], tempos_eco_us[1], valor_adc_ldr))  # valores brutos: tempo do eco de cada sensor (µs) e valor do ADC
        print("[TRATAMENTO]   d1=%s d2=%s lum=%d%%" % (distancias_cm[0], distancias_cm[1], luminosidade_pct))  # distâncias tratadas (cm) e luminosidade (%); %% escreve o símbolo %
        print("[INTERPRETACAO] carro=%s escuro=%s sentido=%d" % (carro_detectado, esta_escuro, sentido_do_carro))  # há carro em cada sensor? é noite? qual o sentido?
        print("[DECISAO]    %s" % estado_do_sistema)  
        print("-" * 30) 
