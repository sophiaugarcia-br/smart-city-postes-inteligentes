# smart-city-postes-inteligentes
Postes inteligentes que iluminam a via à frente do veículo à noite. ESP32 + MicroPython, simulado no Wokwi.



▶ Teste a simulação:  (https://wokwi.com/projects/480116661472806913)

O problema

Em vias pouco movimentadas, a iluminação pública costuma ficar na intensidade máxima a noite toda, mesmo sem ninguém passando. Isso desperdiça energia e causa poluição luminosa, mas desligar as luzes comprometeria a segurança.

A solução
Dois sensores ultrassônicos, um em cada ponta da via, detectam o veículo. O primeiro a detectar define o sentido.
Se estiver escuro, acendem o poste atual e os 5 à frente.
Essa janela de luz avança um poste a cada 500 ms. Os postes ultrapassados apagam.
De dia, os postes ficam apagados.
Se um sensor falhar, todos os postes acendem e um buzzer toca (modo de segurança).
Componentes (simulados)
Componente	Função	Pinos do ESP32
HC-SR04 nº 1	Detecta veículos no ponto A	TRIG 5, ECHO 18
HC-SR04 nº 2	Detecta veículos no ponto B	TRIG 19, ECHO 4
Módulo LDR	Mede a luz ambiente	GPIO 34 (ADC)
8 LEDs	Postes	13, 14, 27, 26, 25, 33, 32, 23
Buzzer	Alerta de falha de sensor	GPIO 15
Como funciona

leitura → tratamento → interpretação → decisão → atuação

Filtro de ruído: média das 3 últimas leituras válidas de distância.
Validação: leituras fora da faixa de 2 a 410 cm são descartadas.
Histerese: abaixo de 30% de luz é noite e acima de 40% é dia, o que evita que os LEDs fiquem piscando.
Detecção de falhas: 5 leituras inválidas seguidas ativam o modo de segurança, com recuperação automática.

Estados do sistema: ESPERA, ILUMINANDO, DIA, FIM e FALHA.

Como testar
Abra o link do Wokwi acima e inicie a simulação.
Deixe o LDR no escuro.
Coloque o sensor 1 abaixo de 100 cm por um instante e depois volte para a via livre.
Veja a luz avançar do poste 1 ao 8. Use o sensor 2 para o sentido contrário.
Desafios resolvidos
A via livre era lida como cerca de 403 cm no Wokwi e tratada como defeito. Ampliamos a faixa válida para 410 cm.
Um carro parado no sensor reiniciava o trajeto. Criamos uma trava que espera os dois sensores ficarem livres.
Limitações e próximos passos
O sistema acompanha um veículo por vez.
A velocidade não é medida, então a luz avança em ritmo fixo.
Um carro lento, que chegue ao segundo sensor depois do fim da sequência, pode ser lido como um novo carro no sentido contrário.
