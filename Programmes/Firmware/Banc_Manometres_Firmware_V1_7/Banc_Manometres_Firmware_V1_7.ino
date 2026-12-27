// ==========================================
// BANC DE VERIFICATION DES MANOMETRES
// FIRMWARE V1.7 - REGULATION PHYSIQUE ET NOYAU MULTIPALIERS
// ATmega1284 - 16 MHz externe
// UART0 - 4800 bauds
// REG_RUN : sorties actives sur demande explicite ; REG_DRY : diagnostic
// REG_RUN_MULTI / REG_RUN_NEXT : reserves au futur superviseur multipaliers.
// Aucune minuterie de palier dans le firmware : chaque transition est explicite.
// ==========================================

#include <Arduino.h>
#include <avr/io.h>
#include <avr/wdt.h>
#include <avr/interrupt.h>

// Sauver la cause du reset et desactiver le WDT avant main().
uint8_t man_cause_reset __attribute__((section(".noinit")));
void man_wdt_boot(void) __attribute__((used, naked, section(".init3")));
void man_wdt_boot(void) {
    man_cause_reset = MCUSR;
    MCUSR = 0;
    wdt_disable();
}
// Trace SRAM conservee lors d'un reset WDT (pas d'ecriture EEPROM).
// Elle n'est reconnue que si MCUSR confirme ce type de reset.
volatile uint16_t man_irq_magic __attribute__((section(".noinit")));
volatile uint16_t man_irq_inverse __attribute__((section(".noinit")));
static bool man_irq_boot = false;

ISR(BADISR_vect) {
    // Une interruption non geree ne doit jamais laisser une sortie active.
    PORTD &= 0x0F;
    TCCR1A &= ~(_BV(COM1B1) | _BV(COM1B0));
    man_irq_inverse = 0x58C2U;
    man_irq_magic = 0xA73DU;
    wdt_enable(WDTO_15MS);
    for (;;) { }
}

#include <EEPROM.h>
#include <math.h>
#include <string.h>
#include <stdio.h>

#if F_CPU != 16000000UL
#error "Selectionner 16 MHz external dans MightyCore"
#endif

#define UART_BAUDRATE 4800
#define ADC_MPX 0
#define ADC_HONEYWELL 1
#define INTERVALLE_MESURE 1000UL

unsigned long dernier_envoi = 0;

// ==========================================
// CONFIGURATION DES CAPTEURS
// ==========================================

const float HONEYWELL_P_MAX = 344.7379f;
const float HONEYWELL_ADC_MIN = 102.3f;
const float HONEYWELL_ADC_MAX = 920.7f;

const float HONEYWELL_ZERO_DEFAUT = 97.0f;
const float HONEYWELL_GAIN = 1.0f;

float honeywell_adc_zero = HONEYWELL_ZERO_DEFAUT;

const float TENSION_REFERENCE = 5.08f;
const float MPX_SENSIBILITE_V_MBAR = 0.0112896f;
const float MPX_ZERO_DEFAUT_ADC = 112.0f;

float mpx_adc_zero = MPX_ZERO_DEFAUT_ADC;
bool mpx_zero_en_eeprom = false;

const float MPX_PRESSION_DIAG_MIN = -50.0f;
const float MPX_PRESSION_DIAG_MAX = 400.0f;

// ==========================================
// STRUCTURES EEPROM
// ==========================================

const uint32_t EEPROM_SIGNATURE = 0x484E5737UL;
const uint16_t EEPROM_VERSION = 1;

struct ConfigurationZero {
    uint32_t signature;
    uint16_t version;
    uint16_t adc_zero_x16;
    uint16_t verification;
};

const uint32_t EEPROM_MPX_SIGNATURE = 0x4D505830UL;
const uint16_t EEPROM_MPX_VERSION = 1;

struct ConfigurationZeroMPX {
    uint32_t signature;
    uint16_t version;
    uint16_t adc_zero_x16;
    uint16_t verification;
};

const int EEPROM_MPX_ADRESSE =
    sizeof(ConfigurationZero);

struct MesureCapteur {
    uint16_t adc;
    float tension;
    float pression;
    bool valide;
};

uint16_t calculer_verification(
    const ConfigurationZero &config
);

uint16_t calculer_verification_MPX(
    const ConfigurationZeroMPX &config
);

MesureCapteur mesurer_Honeywell();
MesureCapteur mesurer_MPX();

void envoyer_mesures(
    MesureCapteur honeywell,
    MesureCapteur mpx
);

// ==========================================
// VERIFICATION EEPROM
// ==========================================

uint16_t calculer_verification(
    const ConfigurationZero &config
) {
    uint16_t resultat = 0xA55A;

    resultat ^= (uint16_t)config.signature;
    resultat ^= (uint16_t)(config.signature >> 16);
    resultat ^= config.version;
    resultat ^= config.adc_zero_x16;

    return resultat;
}

uint16_t calculer_verification_MPX(
    const ConfigurationZeroMPX &config
) {
    uint16_t resultat = 0x5AA5;

    resultat ^= (uint16_t)config.signature;
    resultat ^= (uint16_t)(config.signature >> 16);
    resultat ^= config.version;
    resultat ^= config.adc_zero_x16;

    return resultat;
}

// ==========================================
// CHARGEMENT ZERO HONEYWELL
// ==========================================

void charger_zero_Honeywell() {

    ConfigurationZero config;

    EEPROM.get(0, config);

    float zero_lu =
        ((float)config.adc_zero_x16) / 16.0f;

    if (
        config.signature == EEPROM_SIGNATURE &&
        config.version == EEPROM_VERSION &&
        config.verification ==
            calculer_verification(config) &&
        zero_lu >= 60.0f &&
        zero_lu <= 145.0f
    ) {
        honeywell_adc_zero = zero_lu;

    } else {

        honeywell_adc_zero =
            HONEYWELL_ZERO_DEFAUT;
    }
}

bool sauvegarder_zero_Honeywell(
    uint16_t zero_x16
) {
    ConfigurationZero config;

    config.signature = EEPROM_SIGNATURE;
    config.version = EEPROM_VERSION;
    config.adc_zero_x16 = zero_x16;
    config.verification =
        calculer_verification(config);

    EEPROM.put(0, config);

    ConfigurationZero lecture;

    EEPROM.get(0, lecture);

    return (
        lecture.signature == config.signature &&
        lecture.version == config.version &&
        lecture.adc_zero_x16 ==
            config.adc_zero_x16 &&
        lecture.verification ==
            calculer_verification(lecture)
    );
}

// ==========================================
// CHARGEMENT ZERO MPX
// ==========================================

void charger_zero_MPX() {

    ConfigurationZeroMPX config;

    EEPROM.get(EEPROM_MPX_ADRESSE, config);

    float zero_lu =
        ((float)config.adc_zero_x16) / 16.0f;

    if (
        config.signature == EEPROM_MPX_SIGNATURE &&
        config.version == EEPROM_MPX_VERSION &&
        config.verification ==
            calculer_verification_MPX(config) &&
        zero_lu >= 60.0f &&
        zero_lu <= 180.0f
    ) {
        mpx_adc_zero = zero_lu;
        mpx_zero_en_eeprom = true;

    } else {

        mpx_adc_zero = MPX_ZERO_DEFAUT_ADC;
        mpx_zero_en_eeprom = false;
    }
}

bool sauvegarder_zero_MPX(
    uint16_t zero_x16
) {
    ConfigurationZeroMPX config;

    config.signature = EEPROM_MPX_SIGNATURE;
    config.version = EEPROM_MPX_VERSION;
    config.adc_zero_x16 = zero_x16;
    config.verification =
        calculer_verification_MPX(config);

    EEPROM.put(EEPROM_MPX_ADRESSE, config);

    ConfigurationZeroMPX lecture;

    EEPROM.get(EEPROM_MPX_ADRESSE, lecture);

    return (
        lecture.signature == config.signature &&
        lecture.version == config.version &&
        lecture.adc_zero_x16 ==
            config.adc_zero_x16 &&
        lecture.verification ==
            calculer_verification_MPX(lecture)
    );
}

// ==========================================
// INITIALISATION ADC
// ==========================================

void initialiser_ADC() {

    ADMUX = (1 << REFS0);

    ADCSRA =
        (1 << ADEN) |
        (1 << ADPS2) |
        (1 << ADPS1) |
        (1 << ADPS0);

    DIDR0 =
        (1 << ADC0D) |
        (1 << ADC1D);
}

uint16_t lire_ADC(uint8_t canal) {

    ADMUX =
        (1 << REFS0) |
        (canal & 0x07);

    for (uint8_t i = 0; i < 5; i++) {

        ADCSRA |= (1 << ADSC);

        while (ADCSRA & (1 << ADSC)) {
        }
    }

    uint32_t somme = 0;

    for (uint8_t i = 0; i < 16; i++) {

        ADCSRA |= (1 << ADSC);

        while (ADCSRA & (1 << ADSC)) {
        }

        somme += ADC;
    }

    return (uint16_t)(somme / 16);
}

// ==========================================
// FILTRAGE MPX2050DP
// ==========================================

const uint8_t MPX_FENETRE = 8;

float mpx_filtre[MPX_FENETRE];

uint8_t mpx_nombre = 0;
uint8_t mpx_index = 0;

unsigned long mpx_dernier = 0;

bool mpx_bloc_valide = false;

float mpx_brut = 0.0f;

float lire_ADC_MPX() {

    ADMUX = (1 << REFS0) | ADC_MPX;

    for (uint8_t i = 0; i < 5; i++) {

        ADCSRA |= (1 << ADSC);

        while (ADCSRA & (1 << ADSC)) {
        }
    }

    uint32_t somme = 0;

    for (uint8_t i = 0; i < 64; i++) {

        ADCSRA |= (1 << ADSC);

        while (ADCSRA & (1 << ADSC)) {
        }

        somme += ADC;
    }

    return somme / 64.0f;
}

void reinitialiser_filtre_MPX() {

    mpx_nombre = 0;
    mpx_index = 0;
    mpx_bloc_valide = false;
}

void actualiser_filtre_MPX() {

    unsigned long maintenant = millis();

    if (maintenant - mpx_dernier < 25UL) {
        return;
    }

    mpx_dernier = maintenant;

    mpx_brut = lire_ADC_MPX();

    if (
        mpx_brut <= 1.0f ||
        mpx_brut >= 1022.0f
    ) {
        reinitialiser_filtre_MPX();
        return;
    }

    mpx_bloc_valide = true;

    mpx_filtre[mpx_index] = mpx_brut;

    mpx_index =
        (mpx_index + 1) % MPX_FENETRE;

    if (mpx_nombre < MPX_FENETRE) {
        mpx_nombre++;
    }
}

// ==========================================
// CONVERSIONS DES CAPTEURS
// ==========================================

float convertir_ADC_tension(uint16_t adc) {

    return (
        (float)adc * TENSION_REFERENCE
    ) / 1023.0f;
}

float convertir_Honeywell_mbar(uint16_t adc) {

    float pression =
        (((float)adc - honeywell_adc_zero) /
        (HONEYWELL_ADC_MAX - HONEYWELL_ADC_MIN))
        * HONEYWELL_P_MAX;

    return pression * HONEYWELL_GAIN;
}

bool convertir_MPX_mbar(
    float adc,
    float &pression
) {
    if (
        !mpx_zero_en_eeprom ||
        adc <= 1 ||
        adc >= 1022 ||
        MPX_SENSIBILITE_V_MBAR <= 0.0f
    ) {
        pression = 0.0f;
        return false;
    }

    float delta_volts =
        ((float)adc - mpx_adc_zero) *
        (TENSION_REFERENCE / 1023.0f);

    pression =
        delta_volts / MPX_SENSIBILITE_V_MBAR;

    if (
        !isfinite(pression) ||
        pression < MPX_PRESSION_DIAG_MIN ||
        pression > MPX_PRESSION_DIAG_MAX
    ) {
        pression = 0.0f;
        return false;
    }

    return true;
}

MesureCapteur mesurer_Honeywell() {

    MesureCapteur mesure;

    mesure.adc =
        lire_ADC(ADC_HONEYWELL);

    mesure.tension =
        convertir_ADC_tension(mesure.adc);

    mesure.pression =
        convertir_Honeywell_mbar(mesure.adc);

    mesure.valide = true;

    return mesure;
}

MesureCapteur mesurer_MPX() {

    MesureCapteur mesure;

    float adc = mpx_brut;

    if (mpx_nombre == MPX_FENETRE) {

        adc = 0.0f;

        for (uint8_t i = 0; i < MPX_FENETRE; i++) {

            adc += mpx_filtre[i];
        }

        adc /= MPX_FENETRE;
    }

    mesure.adc = (uint16_t)lroundf(adc);

    mesure.tension =
        adc * TENSION_REFERENCE / 1023.0f;

    mesure.pression = 0.0f;

    mesure.valide =
        mpx_bloc_valide &&
        mpx_nombre == MPX_FENETRE &&
        convertir_MPX_mbar(adc, mesure.pression);

    return mesure;
}

// ==========================================
// MISE A ZERO HONEYWELL
// ==========================================

void effectuer_zero_Honeywell() {

    const uint8_t NOMBRE_MESURES = 32;

    uint32_t somme = 0;

    uint16_t minimum = 1023;
    uint16_t maximum = 0;

    for (
        uint8_t i = 0;
        i < NOMBRE_MESURES;
        i++
    ) {
        uint16_t valeur =
            lire_ADC(ADC_HONEYWELL);

        somme += valeur;

        if (valeur < minimum) {
            minimum = valeur;
        }

        if (valeur > maximum) {
            maximum = valeur;
        }

        delay(5);
    }

    float moyenne =
        (float)somme /
        (float)NOMBRE_MESURES;

    if (
        moyenne < 60.0f ||
        moyenne > 145.0f
    ) {
        Serial.println(
            "ZERO_ERREUR,HORS_PLAGE"
        );

        return;
    }

    if ((maximum - minimum) > 3) {

        Serial.println(
            "ZERO_ERREUR,INSTABLE"
        );

        return;
    }

    uint16_t zero_x16 =
        (uint16_t)lroundf(moyenne * 16.0f);

    if (!sauvegarder_zero_Honeywell(zero_x16)) {

        Serial.println(
            "ZERO_ERREUR,EEPROM"
        );

        return;
    }

    honeywell_adc_zero =
        (float)zero_x16 / 16.0f;

    Serial.print("ZERO_OK,");
    Serial.println(honeywell_adc_zero, 2);
}

// ==========================================
// MISE A ZERO MPX2050DP
// ==========================================

void effectuer_zero_MPX() {

    reinitialiser_filtre_MPX();

    const uint8_t NOMBRE_MESURES = 64;

    float somme = 0.0f;
    float minimum = 1023.0f;
    float maximum = 0.0f;

    for (
        uint8_t i = 0;
        i < NOMBRE_MESURES;
        i++
    ) {
        float valeur = lire_ADC_MPX();

        if (
            valeur < 60.0f ||
            valeur > 180.0f
        ) {
            Serial.println(
                "ZERO_MPX_ERREUR,HORS_PLAGE"
            );

            return;
        }

        somme += valeur;

        if (valeur < minimum) {
            minimum = valeur;
        }

        if (valeur > maximum) {
            maximum = valeur;
        }

        delay(5);
    }

    float moyenne =
        somme / (float)NOMBRE_MESURES;

    if (
        moyenne < 60.0f ||
        moyenne > 180.0f
    ) {
        Serial.println(
            "ZERO_MPX_ERREUR,HORS_PLAGE"
        );

        return;
    }

    if ((maximum - minimum) > 8.0f) {

        Serial.println(
            "ZERO_MPX_ERREUR,INSTABLE"
        );

        return;
    }

    uint16_t zero_x16 =
        (uint16_t)lroundf(moyenne * 16.0f);

    if (!sauvegarder_zero_MPX(zero_x16)) {

        Serial.println(
            "ZERO_MPX_ERREUR,EEPROM"
        );

        return;
    }

    mpx_adc_zero =
        (float)zero_x16 / 16.0f;

    mpx_zero_en_eeprom = true;

    Serial.print("ZERO_MPX_OK,");
    Serial.println(mpx_adc_zero, 2);
}

// ==========================================
// PROTOCOLE CRC-16
// ==========================================

static uint16_t crc_regulation(
    const char *texte
) {
    uint16_t crc = 0xFFFF;

    while (*texte) {

        crc ^= (uint16_t)(uint8_t)*texte++ << 8;

        for (uint8_t i = 0; i < 8; ++i) {

            crc = (crc & 0x8000) ?
                (uint16_t)((crc << 1) ^ 0x1021) :
                (uint16_t)(crc << 1);
        }
    }

    return crc;
}

static int8_t chiffre_hex(char c) {

    if (c >= '0' && c <= '9') {
        return c - '0';
    }

    if (c >= 'A' && c <= 'F') {
        return c - 'A' + 10;
    }

    return -1;
}

static bool lire_entier_regulation(
    const char *s,
    uint8_t longueur_max,
    unsigned long limite,
    unsigned long &v
) {
    v = 0;

    uint8_t n = 0;

    while (*s) {

        if (
            *s < '0' ||
            *s > '9' ||
            ++n > longueur_max
        ) {
            return false;
        }

        v =
            v * 10UL +
            (unsigned long)(*s++ - '0');

        if (v > limite) {
            return false;
        }
    }

    return n > 0;
}

static void envoyer_regulation(
    const char *contenu
) {
    char suffixe[6];

    snprintf(
        suffixe,
        sizeof(suffixe),
        "*%04X",
        (unsigned int)crc_regulation(contenu)
    );

    Serial.print(contenu);
    Serial.print(suffixe);
    Serial.write((uint8_t)'\n');
}

static void erreur_regulation(
    const char *motif
) {
    char reponse[48];

    snprintf(
        reponse,
        sizeof(reponse),
        "REG_ERR,%s",
        motif
    );

    envoyer_regulation(reponse);
}

static void refus_regulation(
    const char *id,
    const char *motif
) {
    char reponse[80];

    snprintf(
        reponse,
        sizeof(reponse),
        "REG_ACK,%s,REFUS,%s",
        id,
        motif
    );

    envoyer_regulation(reponse);
}

// ==========================================
// MACHINE A ETATS VIRTUELLE V1.1
// AUCUNE SORTIE PHYSIQUE
// ==========================================

enum SimEtat {

    SIM_ATTENTE,
    SIM_VERIFICATIONS,
    SIM_MONTEE,
    SIM_APPROCHE,
    SIM_STABLE,
    SIM_MAINTIEN,
    SIM_ETANCHEITE,
    SIM_PURGE,
    SIM_TERMINE,
    SIM_ARRET,
    SIM_DEFAUT
};

enum SimAction {

    SIM_OFF,
    SIM_RAPIDE,
    SIM_LENTE,
    SIM_VENT
};

static SimEtat sim_etat = SIM_ATTENTE;

static bool sim_mode_etancheite = false;
static bool sim_stable = false;
static bool sim_perte_disponible = false;

// Pressions exprimees en centiemes de mbar.

static long sim_pression = 0;
static long sim_consigne = 0;

static long sim_pression_initiale = 0;
static long sim_perte = 0;

static unsigned long sim_duree = 0;
static unsigned long sim_debut = 0;

static unsigned long sim_dernier_tick = 0;
static unsigned long sim_contact = 0;

static unsigned long sim_recherche = 0;
static unsigned long sim_stable_depuis = 0;

static unsigned long sim_phase_depuis = 0;
static unsigned long sim_fin = 0;

static const char *sim_defaut = "-";

static char sim_operation[9] = "-";

static bool sim_id_connu = false;
static uint32_t sim_dernier_id = 0;

// ==========================================
// NOM DE L'ETAT VIRTUEL
// ==========================================

static const char *sim_nom_etat() {

    switch (sim_etat) {

        case SIM_ATTENTE:
            return "ATTENTE";

        case SIM_VERIFICATIONS:
            return "VERIFICATIONS";

        case SIM_MONTEE:
            return "MONTEE";

        case SIM_APPROCHE:
            return "APPROCHE";

        case SIM_STABLE:
            return "STABILISATION";

        case SIM_MAINTIEN:
            return "MAINTIEN";

        case SIM_ETANCHEITE:
            return "ETANCHEITE";

        case SIM_PURGE:
            return "PURGE";

        case SIM_TERMINE:
            return "TERMINE";

        case SIM_ARRET:
            return "ARRET";

        case SIM_DEFAUT:
            return "DEFAUT";

        default:
            return "INCONNU";
    }
}

static bool simulation_active() {

    return (
        sim_etat != SIM_ATTENTE &&
        sim_etat != SIM_TERMINE &&
        sim_etat != SIM_ARRET &&
        sim_etat != SIM_DEFAUT
    );
}

// ==========================================
// MEMORISATION D'UN DEFAUT VIRTUEL
// ==========================================

static void simulation_defaut(
    const char *motif,
    unsigned long maintenant
) {
    sim_etat = SIM_DEFAUT;
    sim_defaut = motif;
    sim_fin = maintenant;
}

// ==========================================
// REPONSE DES COMMANDES SIM
// ==========================================

static void simulation_ack(
    const char *id,
    const char *motif
) {
    char rep[80];

    if (motif) {

        snprintf(
            rep,
            sizeof(rep),
            "SIM_ACK,%s,REFUS,%s",
            id,
            motif
        );

    } else {

        snprintf(
            rep,
            sizeof(rep),
            "SIM_ACK,%s,OK",
            id
        );
    }

    envoyer_regulation(rep);
}

// ==========================================
// STATUT DE LA SIMULATION
// ==========================================

static void simulation_statut(
    const char *id,
    unsigned long maintenant
) {
    char perte[12];

    if (sim_perte_disponible) {

        snprintf(
            perte,
            sizeof(perte),
            "%ld",
            sim_perte
        );

    } else {

        strcpy(perte, "-");
    }

    unsigned long ecoule = 0;

    if (sim_etat != SIM_ATTENTE) {

        ecoule = (
            (simulation_active() ?
                maintenant : sim_fin)
            - sim_debut
        ) / 1000UL;
    }

    char rep[96];

    int taille = snprintf(
        rep,
        sizeof(rep),
        "SIM_ETAT,%s,%s,%s,%s,%ld,%ld,%lu,%s,%s",
        id,
        sim_operation,
        sim_etat == SIM_ATTENTE ?
            "-" :
            (sim_mode_etancheite ? "E" : "R"),
        sim_nom_etat(),
        sim_consigne,
        sim_pression,
        ecoule,
        perte,
        sim_defaut
    );

    // 96 octets au maximum,
    // CRC et saut de ligne compris.

    if (taille < 0 || taille > 90) {

        erreur_regulation("LONGUEUR");

    } else {

        envoyer_regulation(rep);
    }
}

// ==========================================
// TRAITEMENT DES COMMANDES SIMULATION
// ==========================================

static void traiter_simulation(
    char **champs,
    uint8_t n
) {
    const char *nom = champs[0];
    const char *id = champs[1];

    bool demarrer =
        !strcmp(nom, "SIM_START") ||
        !strcmp(nom, "SIM_ETANCHEITE_START");

    bool statut =
        !strcmp(nom, "SIM_STATUS");

    bool stop =
        !strcmp(nom, "SIM_STOP");

    bool reset =
        !strcmp(nom, "SIM_RESET");

    if (
        !(demarrer || statut || stop || reset)
    ) {
        simulation_ack(id, "INCONNUE");
        return;
    }

    unsigned long consigne = 0;
    unsigned long duree = 0;

    if (demarrer) {

        if (n != 4) {

            simulation_ack(id, "PARAMETRES");

            return;
        }

        if (
            !lire_entier_regulation(
                champs[2],
                5,
                30000UL,
                consigne
            )
        ) {
            simulation_ack(id, "CONSIGNE");
            return;
        }

        if (
            !lire_entier_regulation(
                champs[3],
                4,
                3600UL,
                duree
            ) ||
            !duree
        ) {
            simulation_ack(id, "DUREE");
            return;
        }

    } else if (n != 2) {

        simulation_ack(id, "PARAMETRES");

        return;
    }

    // Identifiants strictement croissants
    // depuis le dernier demarrage du MCU.

    uint32_t seq = 0;

    for (uint8_t i = 0; i < 8; ++i) {

        seq =
            (seq << 4) |
            (uint32_t)chiffre_hex(id[i]);
    }

    if (
        sim_id_connu &&
        seq <= sim_dernier_id
    ) {
        simulation_ack(id, "ID_ANCIEN");
        return;
    }

    sim_id_connu = true;
    sim_dernier_id = seq;

    unsigned long maintenant = millis();

    // ======================================
    // CONSULTATION ET SUPERVISION
    // ======================================

    if (statut) {

        if (
            simulation_active() &&
            maintenant - sim_contact > 3000UL
        ) {
            simulation_defaut(
                "UART",
                maintenant
            );
        }

        if (simulation_active()) {

            sim_contact = maintenant;
        }

        simulation_statut(
            id,
            maintenant
        );

        return;
    }

    // ======================================
    // STOP VIRTUEL
    // ======================================

    if (stop) {

        if (simulation_active()) {

            sim_etat = SIM_ARRET;
            sim_fin = maintenant;
        }

        simulation_ack(id, 0);

        return;
    }

    // ======================================
    // RESET VIRTUEL
    // ======================================

    if (reset) {

        if (
            simulation_active() ||
            sim_etat == SIM_ATTENTE
        ) {
            simulation_ack(
                id,
                "RESET_INTERDIT"
            );

            return;
        }

        // Reinitialisation du modele en RAM.
        // Aucune action sur le circuit physique.

        sim_etat = SIM_ATTENTE;
        sim_pression = 0;
        sim_consigne = 0;

        sim_defaut = "-";
        sim_perte_disponible = false;

        strcpy(sim_operation, "-");

        simulation_ack(id, 0);

        return;
    }

    // ======================================
    // NOUVELLE SIMULATION
    // ======================================

    if (sim_etat != SIM_ATTENTE) {

        simulation_ack(
            id,
            "BANC_OCCUPE"
        );

        return;
    }

    sim_mode_etancheite =
        !strcmp(nom, "SIM_ETANCHEITE_START");

    strcpy(sim_operation, id);

    sim_consigne = (long)consigne;
    sim_pression = 0;

    sim_duree = duree * 1000UL;

    sim_debut = maintenant;
    sim_dernier_tick = maintenant;
    sim_contact = maintenant;
    sim_recherche = maintenant;

    sim_stable = false;
    sim_perte_disponible = false;

    sim_defaut = "-";

    sim_etat = SIM_VERIFICATIONS;

    simulation_ack(id, 0);
}

// ==========================================
// EVOLUTION DU MODELE VIRTUEL
// ==========================================

static void actualiser_simulation() {

    if (!simulation_active()) {
        return;
    }

    unsigned long maintenant = millis();

    // Surveillance du contact UART.

    if (maintenant - sim_contact > 3000UL) {

        simulation_defaut(
            "UART",
            maintenant
        );

        return;
    }

    // Duree maximale du cycle virtuel.

    unsigned long limite =
        sim_duree + 240000UL;

    if (limite < 300000UL) {

        limite = 300000UL;
    }

    if (maintenant - sim_debut >= limite) {

        simulation_defaut(
            "TEMPS_CYCLE",
            maintenant
        );

        return;
    }

    // Controle de la pression virtuelle.

    if (sim_pression > 30000L) {

        simulation_defaut(
            "SURPRESSION",
            maintenant
        );

        return;
    }

    // Evolution du modele environ chaque seconde.

    if (maintenant - sim_dernier_tick < 1000UL) {

        return;
    }

    if (maintenant - sim_dernier_tick > 2000UL) {

        simulation_defaut(
            "TEMPS_TICK",
            maintenant
        );

        return;
    }

    sim_dernier_tick = maintenant;

    SimAction action = SIM_OFF;

    long erreur =
        sim_consigne - sim_pression;

    // ======================================
    // DEPRESSURISATION VIRTUELLE
    // ======================================

    if (sim_etat == SIM_PURGE) {

        if (sim_pression <= 20L) {

            sim_etat = SIM_TERMINE;
            sim_fin = maintenant;

            return;
        }

        if (
            maintenant - sim_phase_depuis
            >= 120000UL
        ) {
            simulation_defaut(
                "TEMPS_PURGE",
                maintenant
            );

            return;
        }

        action = SIM_VENT;

    // ======================================
    // TEST ETANCHEITE VIRTUEL
    // ======================================

    } else if (
        sim_etat == SIM_ETANCHEITE
    ) {

        if (
            maintenant - sim_phase_depuis
            >= sim_duree
        ) {
            sim_perte =
                sim_pression_initiale - sim_pression;

            sim_perte_disponible = true;

            sim_etat = SIM_PURGE;
            sim_phase_depuis = maintenant;

            action = SIM_VENT;
        }

        // Aucune correction pendant cette phase.

    // ======================================
    // MONTEE ET APPROCHE
    // ======================================

    } else if (
        erreur > 200L ||
        erreur < -200L
    ) {

        if (sim_etat == SIM_MAINTIEN) {

            sim_recherche = maintenant;
        }

        sim_stable = false;

        if (
            maintenant - sim_recherche
            >= 60000UL
        ) {
            simulation_defaut(
                "TEMPS_STABLE",
                maintenant
            );

            return;
        }

        if (erreur > 1500L) {

            sim_etat = SIM_MONTEE;
            action = SIM_RAPIDE;

        } else {

            sim_etat = SIM_APPROCHE;

            action =
                erreur > 0 ?
                SIM_LENTE : SIM_VENT;
        }

    // ======================================
    // STABILISATION
    // ======================================

    } else {

        if (sim_etat != SIM_MAINTIEN) {

            if (
                maintenant - sim_recherche
                >= 60000UL
            ) {
                simulation_defaut(
                    "TEMPS_STABLE",
                    maintenant
                );

                return;
            }

            sim_etat = SIM_STABLE;

            if (!sim_stable) {

                sim_stable = true;
                sim_stable_depuis = maintenant;
            }

            if (
                maintenant - sim_stable_depuis
                >= 5000UL
            ) {
                sim_phase_depuis = maintenant;

                if (sim_mode_etancheite) {

                    sim_etat = SIM_ETANCHEITE;

                    sim_pression_initiale =
                        sim_pression;

                } else {

                    sim_etat = SIM_MAINTIEN;
                }
            }
        }

        // ==================================
        // MAINTIEN
        // ==================================

        if (
            sim_etat == SIM_MAINTIEN &&
            maintenant - sim_phase_depuis >= sim_duree
        ) {
            sim_etat = SIM_PURGE;
            sim_phase_depuis = maintenant;

            action = SIM_VENT;

        } else if (
            sim_etat != SIM_ETANCHEITE
        ) {

            if (erreur > 100L) {

                action = SIM_LENTE;

            } else if (erreur < -100L) {

                action = SIM_VENT;
            }
        }
    }

    // ======================================
    // MODELE PNEUMATIQUE FICTIF
    // AUCUNE COMMANDE ELECTRIQUE
    // ======================================

    if (action == SIM_RAPIDE) {

        sim_pression += 1000L;

    } else if (action == SIM_LENTE) {

        sim_pression += 100L;

    } else if (action == SIM_VENT) {

        sim_pression -= 300L;
    }

    // Fuite fictive de 0,10 mbar/s.

    sim_pression -= 10L;

    if (sim_pression < 0) {

        sim_pression = 0;
    }
}

// ==========================================
// DECODAGE DES TRAMES AVEC CRC
// ==========================================

// ==========================================
// MACHINE A ETATS DE REGULATION - V1.3
// Noyau pur, testable avec mesures synthetiques.
// AUCUNE ecriture GPIO. Aucun demarrage physique.
// Pressions exprimees en centiemes de mbar.
// Les seuils de test ne constituent pas une validation pneumatique.
// ==========================================
#include <stdint.h>

enum RegEtat { R_ATTENTE, R_MONTEE, R_APPROCHE, R_STABILISATION,
               R_MAINTIEN, R_ETANCHEITE, R_PURGE, R_TERMINE, R_DEFAUT };
enum RegPompe { R_POMPE_OFF, R_POMPE_RAPIDE, R_POMPE_APPROCHE };
enum RegDefaut { R_AUCUN, R_UART, R_MESURE, R_ECART, R_SURPRESSION,
                 R_PRESSION_NEGATIVE, R_TIMEOUT_MONTEE, R_TIMEOUT_PURGE };
struct RegMesure {
    int32_t h, m;
    bool valides;
    uint32_t date_ms;
};
struct RegSorties {
    RegPompe pompe;
    bool fermer_ev1, fermer_ev2, fermer_ev3;
};

// Prototypes explicites pour le preprocesseur Arduino.
static const char *reg_nom_etat(RegEtat etat);
static const char *reg_nom_defaut(RegDefaut defaut);
static uint8_t reg_masque(RegSorties d);

class RegulationReelle {
public:
    RegEtat etat = R_ATTENTE;
    RegDefaut defaut = R_AUCUN;
    int32_t consigne = 0, limite = 0;
    int32_t pression_initiale = 0, perte = 0;
    bool perte_disponible = false;
    RegSorties demande = {R_POMPE_OFF, false, false, false};

    bool actif() const {
        return etat >= R_MONTEE && etat <= R_PURGE;
    }

    void defaut_externe(RegDefaut code) { faute(code); }

    bool demarrer(int32_t cible, int32_t branche, bool etancheite,
                  uint32_t t, uint32_t dernier_uart, const RegMesure &s,
                  bool multipalier = false) {
        if ((multipalier && etancheite) || etat != R_ATTENTE || (branche != 20000L && branche != 30000L)
            || cible < 0 || cible > branche || t - dernier_uart > 3000UL
            || !atmosphere(t, s)) return false;
        consigne = cible;
        limite = branche;
        mode_etancheite = etancheite;
        mode_multi = multipalier;
        debut = t;
        etat = R_MONTEE;
        actualiser(t, dernier_uart, s);
        return true;
    }

    bool multipalier() const { return mode_multi; }

    // Conserve la meme operation, la meme branche et les protections.
    // Chaque palier recommence sa propre acquisition et stabilisation.
    bool changer_palier(int32_t cible, uint32_t t, uint32_t dernier_uart,
                        const RegMesure &s) {
        if (!mode_multi || mode_etancheite || etat != R_MAINTIEN
            || cible < 0 || cible > limite) return false;
        actualiser(t, dernier_uart, s);
        if (etat != R_MAINTIEN) return false; // mesure perdue ou hors tolerance
        consigne = cible;
        debut = t;
        etat = R_APPROCHE;
        actualiser(t, dernier_uart, s);
        return actif() && etat != R_PURGE;
    }

    void arreter(uint32_t t) {
        if (!actif() || etat == R_PURGE) return;
        etat = R_PURGE;
        debut_purge = t;
        demande = {R_POMPE_OFF, limite == 30000L, false, false};
    }

    bool reinitialiser(uint32_t t, uint32_t dernier_uart, const RegMesure &s) {
        if (actif() || t - dernier_uart > 3000UL || !atmosphere(t, s)) return false;
        *this = RegulationReelle();
        return true;
    }

    void actualiser(uint32_t t, uint32_t dernier_uart, const RegMesure &s) {
        if (!actif()) return;
        if (t - dernier_uart > 3000UL) { faute(R_UART); return; }
        if (!fraiche(t, s)) { faute(R_MESURE); return; }
        if (s.h > limite || s.m > limite) { faute(R_SURPRESSION); return; }
        if (s.h < -200L || s.m < -200L) { faute(R_PRESSION_NEGATIVE); return; }
        if (s.h - s.m > 300L || s.m - s.h > 300L) { faute(R_ECART); return; }
        const int32_t p = (s.h + s.m) / 2;
        if (etat == R_PURGE) {
            if (atmosphere(t, s)) {
                etat = R_TERMINE;
                repos();
            } else if (t - debut_purge >= 120000UL) {
                faute(R_TIMEOUT_PURGE);
            } else {
                demande = {R_POMPE_OFF, limite == 30000L, false, false};
            }
            return;
        }
        // Aucun rattrapage de pression en etancheite, quelle que soit la fuite.
        if (etat == R_ETANCHEITE) {
            perte = pression_initiale - p;
            isoler();
            return;
        }
        if (etat == R_MAINTIEN) {
            // En multipaliers seulement, tout ecart remet le palier en
            // acquisition. La supervision ne compte pas une fausse stabilite.
            if (mode_multi && (p < consigne - 200L || p > consigne + 200L)) {
                debut = t;
                regler(p, true);
            } else regler(p, false);
            return;
        }
        // Temps maximal d'acquisition initiale, pas de minuterie en maintien.
        if (t - debut >= 60000UL) { faute(R_TIMEOUT_MONTEE); return; }
        if (p >= consigne - 200L && p <= consigne + 200L) {
            if (etat != R_STABILISATION) { etat = R_STABILISATION; debut_stable = t; }
            isoler();
            if (t - debut_stable >= 5000UL) {
                if (mode_etancheite) {
                    etat = R_ETANCHEITE;
                    pression_initiale = p;
                    perte = 0;
                    perte_disponible = true;
                } else etat = R_MAINTIEN;
            }
            return;
        }
        regler(p, true);
    }

private:
    bool mode_etancheite = false;
    bool mode_multi = false;
    uint32_t debut = 0, debut_stable = 0, debut_purge = 0;
    static bool fraiche(uint32_t t, const RegMesure &s) {
        return s.valides && t - s.date_ms <= 1500UL
            && s.h >= -5000L && s.h <= 40000L
            && s.m >= -5000L && s.m <= 40000L;
    }
    static bool atmosphere(uint32_t t, const RegMesure &s) {
        return fraiche(t, s) && s.h >= -200L && s.h <= 200L
            && s.m >= -200L && s.m <= 200L
            && s.h - s.m <= 300L && s.m - s.h <= 300L;
    }
    void repos() { demande = {R_POMPE_OFF, false, false, false}; }
    void isoler() { demande = {R_POMPE_OFF, limite == 30000L, true, true}; }
    void faute(RegDefaut code) { etat = R_DEFAUT; defaut = code; repos(); }
    void regler(int32_t p, bool acquisition) {
        isoler();
        if (p < consigne - 200L) {
            const bool rapide = p < consigne - 1000L;
            demande.pompe = rapide ? R_POMPE_RAPIDE : R_POMPE_APPROCHE;
            if (acquisition) etat = rapide ? R_MONTEE : R_APPROCHE;
        } else if (p > consigne + 200L) {
            demande.fermer_ev3 = false;
            if (acquisition) etat = R_APPROCHE;
        }
    }
};

// Tests synthetiques autonomes. Aucun acces GPIO ni ADC ni EEPROM.
static const char *tester_regulation_reelle() {
    RegulationReelle r;
    RegMesure s = {0, 0, true, 0};
    if (!r.demarrer(10000L, 30000L, false, 0, 0, s) ||
        r.demande.pompe != R_POMPE_RAPIDE || !r.demande.fermer_ev1)
        return "DEMARRAGE";
    s = {9500, 9500, true, 1000}; r.actualiser(1000, 1000, s);
    if (r.etat != R_APPROCHE || r.demande.pompe != R_POMPE_APPROCHE) return "APPROCHE";
    for (uint32_t t = 2000; t <= 7000; t += 1000) {
        s = {10000, 10000, true, t}; r.actualiser(t, t, s);
    }
    if (r.etat != R_MAINTIEN) return "STABILITE";
    for (uint32_t t = 8000; t <= 128000; t += 1000) {
        s = {10000, 10000, true, t}; r.actualiser(t, t, s);
        if (r.etat != R_MAINTIEN) return "MAINTIEN_INDEFINI";
    }
    s = {9700, 9700, true, 129000}; r.actualiser(129000, 129000, s);
    if (r.demande.pompe == R_POMPE_OFF) return "COMPENSATION";
    s = {10500, 10500, true, 130000}; r.actualiser(130000, 130000, s);
    if (r.demande.pompe != R_POMPE_OFF || r.demande.fermer_ev3) return "PURGE_FINE";
    r.arreter(130000); r.arreter(131000);
    s = {0, 0, true, 132000}; r.actualiser(132000, 132000, s);
    if (r.etat != R_TERMINE || !r.reinitialiser(132000, 132000, s)) return "STOP_PURGE";
    if (!r.demarrer(10000L, 20000L, true, 132000, 132000, s)) return "ETANCHEITE_DEBUT";
    for (uint32_t t = 133000; t <= 138000; t += 1000) {
        s = {10000, 10000, true, t}; r.actualiser(t, t, s);
    }
    if (r.etat != R_ETANCHEITE || r.demande.fermer_ev1) return "ETANCHEITE";
    for (uint32_t t = 139000; t <= 259000; t += 1000) {
        s = {9500, 9500, true, t}; r.actualiser(t, t, s);
        if (r.etat != R_ETANCHEITE || r.demande.pompe != R_POMPE_OFF ||
            !r.demande.fermer_ev2 || !r.demande.fermer_ev3 || r.perte != 500)
            return "ETANCHEITE_SANS_COMPENSATION";
    }
    r.arreter(260000); s = {0, 0, true, 261000}; r.actualiser(261000, 261000, s);
    if (!r.reinitialiser(261000, 261000, s)) return "RESET";
    if (r.demarrer(21000, 20000, false, 261000, 261000, s)) return "LIMITE_BRANCHE";
    r.demarrer(10000, 30000, false, 261000, 261000, s);
    s = {30100, 29900, true, 262000}; r.actualiser(262000, 262000, s);
    if (r.defaut != R_SURPRESSION || r.demande.pompe != R_POMPE_OFF) return "SURPRESSION";
    if (r.reinitialiser(262000, 262000, s) || r.demarrer(10000, 30000, false, 262000, 262000, s)) return "VERROU_DEFAUT";
    s = {0, 0, true, 263000}; r.reinitialiser(263000, 263000, s);
    r.demarrer(10000, 30000, false, 263000, 263000, s);
    s = {0, 0, true, 267000}; r.actualiser(267000, 263000, s);
    if (r.defaut != R_UART) return "UART";
    r.reinitialiser(267000, 267000, s); r.demarrer(10000, 30000, false, 267000, 267000, s);
    r.actualiser(269000, 269000, s); if (r.defaut != R_MESURE) return "PEREMPTION";
    s = {0, 0, true, 270000}; r.reinitialiser(270000, 270000, s);
    r.demarrer(10000, 30000, false, 270000, 270000, s);
    s = {100, 500, true, 271000}; r.actualiser(271000, 271000, s);
    if (r.defaut != R_ECART) return "ECART";
    s = {0, 0, true, 272000}; r.reinitialiser(272000, 272000, s);
    r.demarrer(10000, 30000, false, 272000, 272000, s);
    s = {0, 0, true, 332000}; r.actualiser(332000, 332000, s);
    if (r.defaut != R_TIMEOUT_MONTEE) return "TIMEOUT_MONTEE";
    r.reinitialiser(332000, 332000, s); r.demarrer(10000, 30000, false, 332000, 332000, s);
    r.arreter(332000); s = {1000, 1000, true, 452000}; r.actualiser(452000, 452000, s);
    if (r.defaut != R_TIMEOUT_PURGE) return "TIMEOUT_PURGE";
    // Mesures explicitement invalides.
    s = {0, 0, true, 453000}; r.reinitialiser(453000, 453000, s);
    r.demarrer(10000, 30000, false, 453000, 453000, s);
    s.valides = false; r.actualiser(453000, 453000, s);
    if (r.defaut != R_MESURE) return "INVALIDITE";
    // Consigne nulle, aucun ordre de gonflage, y compris au demarrage.
    s = {0, 0, true, 454000}; r.reinitialiser(454000, 454000, s);
    if (!r.demarrer(0, 20000, false, 454000, 454000, s) ||
        r.demande.pompe != R_POMPE_OFF) return "CONSIGNE_NULLE";
    if (r.demarrer(10000, 30000, false, 454000, 454000, s)) return "DOUBLE_DEMARRAGE";
    for (uint32_t t = 455000; t <= 459000; t += 1000) {
        s = {0, 0, true, t}; r.actualiser(t, t, s);
    }
    if (r.etat != R_MAINTIEN || r.demande.pompe != R_POMPE_OFF) return "MAINTIEN_ZERO";
    s = {-201, -201, true, 460000}; r.actualiser(460000, 460000, s);
    if (r.defaut != R_PRESSION_NEGATIVE) return "PRESSION_NEGATIVE";
    // Horloge millis() modulo 2^32.
    RegulationReelle w;
    const uint32_t avant = UINT32_MAX - 1000UL;
    s = {0, 0, true, avant};
    if (!w.demarrer(0, 20000, false, avant, avant, s)) return "HORLOGE_DEBUT";
    for (uint32_t i = 1; i <= 5; ++i) {
        const uint32_t t = avant + i * 1000UL;
        s = {0, 0, true, t}; w.actualiser(t, t, s);
    }
    if (w.etat != R_MAINTIEN) return "HORLOGE_ROLLOVER";
    return "OK";
}

// Autotest du noyau multipaliers : aucune sortie physique touchee.
static const char *tester_multipaliers() {
    RegulationReelle r;
    RegMesure s = {0, 0, true, 0};
    if (!r.demarrer(0, 20000, false, 0, 0, s, true)) return "MULTI_START";
    if (r.changer_palier(5000,0,0,s)) return "MULTI_PREMATURE";
    for (uint32_t t=1000;t<=5000;t+=1000) {
        s={0,0,true,t}; r.actualiser(t,t,s);
    }
    if (!r.multipalier() || r.etat!=R_MAINTIEN) return "MULTI_ZERO";
    if (r.changer_palier(20100,5000,5000,s) || r.changer_palier(-1,5000,5000,s))
        return "MULTI_LIMITE";
    if (!r.changer_palier(5000,5000,5000,s) || r.consigne!=5000 ||
        r.etat!=R_MONTEE || r.demande.pompe!=R_POMPE_RAPIDE) return "MULTI_MONTEE";
    for (uint32_t t=6000;t<=11000;t+=1000) {
        s={5000,5000,true,t}; r.actualiser(t,t,s);
    }
    if (r.etat!=R_MAINTIEN) return "MULTI_STABLE";
    if (!r.changer_palier(2000,11000,11000,s) || r.etat!=R_APPROCHE ||
        r.demande.pompe!=R_POMPE_OFF || r.demande.fermer_ev3 ||
        !r.demande.fermer_ev2) return "MULTI_DESCENTE";
    for (uint32_t t=12000;t<=17000;t+=1000) {
        s={2000,2000,true,t};r.actualiser(t,t,s);
    }
    if (r.etat!=R_MAINTIEN) return "MULTI_STABLE_DESCENTE";
    s={2300,2300,true,18000};r.actualiser(18000,18000,s);
    if (r.etat==R_MAINTIEN || r.changer_palier(0,18000,18000,s)) return "MULTI_REPRISE";
    for (uint32_t t=19000;t<=24000;t+=1000) {
        s={2000,2000,true,t}; r.actualiser(t,t,s);
    }
    if (r.etat!=R_MAINTIEN || !r.changer_palier(2000,24000,24000,s)
        || r.etat!=R_STABILISATION) return "MULTI_REPETITION";
    for (uint32_t t=25000;t<=29000;t+=1000) {
        s={2000,2000,true,t}; r.actualiser(t,t,s);
    }
    if (r.etat!=R_MAINTIEN || !r.changer_palier(0,29000,29000,s)) return "MULTI_RETOUR_ZERO";
    for (uint32_t t=30000;t<=35000;t+=1000) {
        s={0,0,true,t};r.actualiser(t,t,s);
    }
    if (r.etat!=R_MAINTIEN) return "MULTI_ZERO_FINAL";
    r.arreter(35000);
    if (r.changer_palier(5000,35000,35000,s)) return "MULTI_APRES_STOP";
    r.actualiser(35000,35000,s);
    if (r.etat!=R_TERMINE || !r.reinitialiser(35000,35000,s) || r.multipalier())
        return "MULTI_RESET";
    // Aucun changement en regulation normale ou etancheite.
    for (uint8_t mode=0;mode<2;++mode) {
        s={0,0,true,40000};
        if (!r.demarrer(0,20000,mode!=0,40000,40000,s)) return "MULTI_MODE_START";
        for (uint32_t t=41000;t<=45000;t+=1000) {
            s={0,0,true,t};r.actualiser(t,t,s);
        }
        if (r.changer_palier(5000,45000,45000,s)) return "MULTI_MODE_INTERDIT";
        r.arreter(45000);r.actualiser(45000,45000,s);
        if (!r.reinitialiser(45000,45000,s)) return "MULTI_MODE_RESET";
    }
    // Perte UART, mesure invalide et surpression pendant la transition.
    for (uint8_t test=0;test<3;++test) {
        r=RegulationReelle();s={0,0,true,0};
        r.demarrer(0,20000,false,0,0,s,true);
        for (uint32_t t=1000;t<=5000;t+=1000) {
            s={0,0,true,t};r.actualiser(t,t,s);
        }
        s={0,0,true,6000};
        if (test==1) s.valides=false;
        if (test==2) s.h=20100;
        if (r.changer_palier(5000,6000,test==0?2000:6000,s)) return "MULTI_DEFAUT_REFUS";
        RegDefaut attendu=test==0?R_UART:test==1?R_MESURE:R_SURPRESSION;
        if (r.etat!=R_DEFAUT || r.defaut!=attendu || r.demande.pompe!=R_POMPE_OFF ||
            r.demande.fermer_ev1 || r.demande.fermer_ev2 || r.demande.fermer_ev3)
            return "MULTI_DEFAUT_SORTIES";
    }
    // Timeout repart a zero a chaque nouvelle consigne.
    r=RegulationReelle();s={0,0,true,0};
    r.demarrer(0,20000,false,0,0,s,true);
    for (uint32_t t=1000;t<=5000;t+=1000) {s={0,0,true,t};r.actualiser(t,t,s);}
    s={0,0,true,100000};r.actualiser(100000,100000,s);
    if (!r.changer_palier(5000,100000,100000,s)) return "MULTI_LONG_MAINTIEN";
    s={0,0,true,159999};r.actualiser(159999,159999,s);
    if (r.etat==R_DEFAUT) return "MULTI_TIMEOUT_PREMATURE";
    s={0,0,true,160000};r.actualiser(160000,160000,s);
    if (r.defaut!=R_TIMEOUT_MONTEE) return "MULTI_TIMEOUT";
    return "OK";
}

// ==========================================
// SUPERVISION DU NOYAU SUR MESURES REELLES - V1.4
// Mode DIAGNOSTIC uniquement. Pas de sortie physique.
// REG_DRY_START / REG_DRY_LEAK : ID, consigne, branche (centiemes)
// REG_DRY_STATUS / REG_DRY_STOP / REG_DRY_RESET : ID
// ==========================================
static RegulationReelle reg_dry;
static RegMesure reg_dry_mesure = {0, 0, false, 0};
static uint32_t reg_dry_contact = 0;
static bool reg_dry_id_connu = false;
static uint32_t reg_dry_dernier_id = 0;

static void reg_dry_lire_mesure() {
    const MesureCapteur h = mesurer_Honeywell();
    const MesureCapteur m = mesurer_MPX();
    const uint32_t maintenant = millis();
    bool ok = h.valide && m.valide && h.adc > 1 && h.adc < 1022
        && m.adc > 1 && m.adc < 1022 && isfinite(h.pression) && isfinite(m.pression)
        && h.pression >= -50.0f && h.pression <= 400.0f
        && m.pression >= -50.0f && m.pression <= 400.0f
        && maintenant - mpx_dernier <= 150UL;
    reg_dry_mesure = {ok ? (int32_t)lroundf(h.pression * 100.0f) : 0,
                      ok ? (int32_t)lroundf(m.pression * 100.0f) : 0,
                      ok, maintenant};
}

static void reg_dry_actualiser() {
    if (!reg_dry.actif()) return;
    if ((uint32_t)millis() - reg_dry_mesure.date_ms >= 100UL)
        reg_dry_lire_mesure();
    reg_dry.actualiser(millis(), reg_dry_contact, reg_dry_mesure);
}

static const char *reg_nom_etat(RegEtat etat) {
    switch (etat) {
        case R_ATTENTE: return "ATTENTE";
        case R_MONTEE: return "MONTEE";
        case R_APPROCHE: return "APPROCHE";
        case R_STABILISATION: return "STABILISATION";
        case R_MAINTIEN: return "MAINTIEN";
        case R_ETANCHEITE: return "ETANCHEITE";
        case R_PURGE: return "PURGE";
        case R_TERMINE: return "TERMINE";
        default: return "DEFAUT";
    }
}
static const char *reg_nom_defaut(RegDefaut defaut) {
    switch (defaut) {
        case R_UART: return "UART";
        case R_MESURE: return "MESURE";
        case R_ECART: return "ECART";
        case R_SURPRESSION: return "SURPRESSION";
        case R_PRESSION_NEGATIVE: return "PRESSION_NEGATIVE";
        case R_TIMEOUT_MONTEE: return "TIMEOUT_MONTEE";
        case R_TIMEOUT_PURGE: return "TIMEOUT_PURGE";
        default: return "-";
    }
}
static void reg_dry_ack(const char *id) {
    char rep[32]; snprintf(rep, sizeof(rep), "REG_ACK,%s,OK", id);
    envoyer_regulation(rep);
}
static void reg_dry_statut(const char *id) {
    // Masque DEMANDE : bit0 pompe, bit1 EV1, bit2 EV2, bit3 EV3.
    // Le masque APPLIQUE est la lecture du latch PORTD, pas un retour de position.
    const unsigned int demande = (reg_dry.demande.pompe != R_POMPE_OFF ? 1 : 0)
        | (reg_dry.demande.fermer_ev1 ? 2 : 0)
        | (reg_dry.demande.fermer_ev2 ? 4 : 0)
        | (reg_dry.demande.fermer_ev3 ? 8 : 0);
    const unsigned int applique = (PORTD >> 4) & 15;
    char rep[96];
    const long pression = reg_dry_mesure.valides
        ? (long)((reg_dry_mesure.h + reg_dry_mesure.m) / 2) : 0L;
    // ID, etat, demande, applique, mode pompe, pression, validite, defaut.
    snprintf(rep, sizeof(rep), "REG_DRY_ETAT,%s,%s,%u,%u,%u,%ld,%u,%s",
             id, reg_nom_etat(reg_dry.etat), demande, applique,
             (unsigned int)reg_dry.demande.pompe, pression,
             (unsigned int)reg_dry_mesure.valides, reg_nom_defaut(reg_dry.defaut));
    envoyer_regulation(rep);
}
static void traiter_reg_dry(char **champs, uint8_t n) {
    const char *nom = champs[0], *id = champs[1];
    bool depart = !strcmp(nom, "REG_DRY_START") || !strcmp(nom, "REG_DRY_LEAK");
    bool statut = !strcmp(nom, "REG_DRY_STATUS");
    bool stop = !strcmp(nom, "REG_DRY_STOP");
    bool reset = !strcmp(nom, "REG_DRY_RESET");
    if (!depart && !statut && !stop && !reset) { refus_regulation(id, "INCONNUE"); return; }
    if (n != (depart ? 4 : 2)) { refus_regulation(id, "PARAMETRES"); return; }
    uint32_t seq = 0;
    for (uint8_t i = 0; i < 8; ++i) seq = (seq << 4) | (uint8_t)chiffre_hex(id[i]);
    if (reg_dry_id_connu && seq <= reg_dry_dernier_id) { refus_regulation(id, "ID_REUTILISE"); return; }
    reg_dry_id_connu = true; reg_dry_dernier_id = seq;
    // Un heartbeat tardif ne peut pas ressusciter une operation.
    reg_dry_actualiser();
    if (statut) {
        if (reg_dry.actif()) reg_dry_contact = millis();
        else reg_dry_lire_mesure();
        reg_dry_statut(id); return;
    }
    if (stop) {
        reg_dry.arreter(millis()); reg_dry_ack(id); return;
    }
    if (simulation_active()) { refus_regulation(id, "SIMULATION_ACTIVE"); return; }
    if (reset) {
        reg_dry_lire_mesure(); const uint32_t t = millis();
        if (!reg_dry.reinitialiser(t, t, reg_dry_mesure)) { refus_regulation(id, "RESET_INTERDIT"); return; }
        reg_dry_ack(id); return;
    }
    unsigned long cible, branche;
    if (!lire_entier_regulation(champs[2], 5, 30000UL, cible) ||
        !lire_entier_regulation(champs[3], 5, 30000UL, branche) ||
        (branche != 20000UL && branche != 30000UL) || cible > branche) {
        refus_regulation(id, "CONSIGNE"); return;
    }
    if (reg_dry.etat != R_ATTENTE) { refus_regulation(id, "BANC_OCCUPE"); return; }
    reg_dry_lire_mesure(); const uint32_t t = millis();
    if (!reg_dry.demarrer((int32_t)cible, (int32_t)branche,
        !strcmp(nom, "REG_DRY_LEAK"), t, t, reg_dry_mesure)) {
        refus_regulation(id, "PRESSION_OU_MESURE"); return;
    }
    reg_dry_contact = t;
    reg_dry_ack(id);
}

// ==========================================
// V1.5 - ESSAIS MANUELS ELECTRIQUES, HORS CIRCUIT PNEUMATIQUE
// Autorisation logicielle par le superviseur TFT (UART de confiance).
// Ce protocole ne constitue PAS un arret d'urgence materiel.
// ==========================================
static const uint32_t MAN_SESSION_MS = 60000UL;
static const uint32_t MAN_CONTACT_MS = 3000UL;
static const uint32_t MAN_IMPULSION_MS = 5000UL;
static const uint32_t MAN_PAUSE_MS = 5000UL;
static bool man_autorise = false, man_pause = false, man_id_connu = false;
static uint8_t man_sortie = 0;
static uint32_t man_debut = 0, man_contact = 0, man_pulse = 0, man_fin = 0;
static uint32_t man_dernier_id = 0;
static const char *man_defaut = "-";

// ==========================================
// V1.7 - REGULATION PHYSIQUE
// Protocole distinct REG_RUN_*, le diagnostic reste sans action.
// PD4 : pompe (OC1B), PD5 : EV1, PD6 : EV2, PD7 : EV3.
// Hypothese verifiee en essai pneumatique avant raccordement : EV NO.
// PWM basse frequence provisoire : 1 Hz, 25% en approche ; 100% en montee.
// Les soupapes et les limites physiques ne sont pas remplacees par ce code.
// ==========================================
static RegulationReelle reg_live;
static bool reg_live_id_connu = false, reg_live_pwm = false;
static uint32_t reg_live_id = 0, reg_live_contact = 0, reg_live_debut = 0;
static uint32_t reg_live_fin = 0;
static char reg_live_operation[9] = "-";
static uint32_t reg_live_vannes_depuis = 0, reg_live_recherche = 0;
static bool reg_live_recherche_active = false, reg_live_etancheite = false;
static uint8_t reg_live_vannes = 0, reg_live_duty = 0;
static const uint32_t REG_VANNES_MS = 250UL;
static const uint32_t REG_MESURE_MAX_MS = 250UL;
static const uint16_t REG_PWM_TOP = 62499U;  // 16MHz / 256 / 62500 = 1Hz
static const uint16_t REG_PWM_COMPARE = 15624U; // 25% provisoire

static void reg_live_pompe_off() {
    // Precharger le latch bas, deconnecter OC1B, arreter le Timer1.
    PORTD &= ~_BV(PD4);
    TCCR1A &= ~(_BV(COM1B1) | _BV(COM1B0));
    TCCR1B = 0;
    reg_live_pwm = false;
    reg_live_duty = 0;
}

static void reg_live_repos() {
    reg_live_pompe_off();
    PORTD &= 0x0F;
    reg_live_vannes = 0;
    wdt_disable();
}

static uint8_t reg_masque(RegSorties d) {
    return (d.pompe != R_POMPE_OFF ? 1 : 0)
        | (d.fermer_ev1 ? 2 : 0) | (d.fermer_ev2 ? 4 : 0)
        | (d.fermer_ev3 ? 8 : 0);
}

static void reg_live_appliquer(uint32_t t) {
    if (!reg_live.actif()) { reg_live_repos(); return; }
    const uint8_t vannes = reg_masque(reg_live.demande) & 14;
    if (vannes != reg_live_vannes) {
        reg_live_pompe_off(); // avant toute ouverture/fermeture de vanne
        PORTD = (PORTD & 0x0F) | (vannes << 4);
        reg_live_vannes = vannes;
        reg_live_vannes_depuis = t;
    }
    const bool purge_fermee = (vannes & 12) == 12;
    if (reg_live.demande.pompe == R_POMPE_OFF || !purge_fermee
        || t - reg_live_vannes_depuis < REG_VANNES_MS) {
        reg_live_pompe_off();
        return;
    }
    if (reg_live.demande.pompe == R_POMPE_RAPIDE) {
        if (reg_live_pwm || reg_live_duty != 100) {
            reg_live_pompe_off();
            PORTD |= _BV(PD4);
            reg_live_duty = 100;
        }
        return;
    }
    if (!reg_live_pwm) {
        reg_live_pompe_off();
        // Mode 14 Fast PWM, TOP ICR1, sortie OC1B non inversee.
        // Timer1 dedie a la pompe, OC1A deconnecte, aucune IRQ Timer1.
        TCCR1A = 0;
        TCCR1B = 0;
        TIMSK1 = 0;
        TCNT1 = 0;
        ICR1 = REG_PWM_TOP;
        OCR1B = REG_PWM_COMPARE;
        TCCR1A = _BV(COM1B1) | _BV(WGM11);
        TCCR1B = _BV(WGM13) | _BV(WGM12) | _BV(CS12);
        reg_live_pwm = true;
        reg_live_duty = 25;
    }
}

static void reg_live_actualiser() {
    if (!reg_live.actif()) return;
    uint32_t t = millis();
    if (t - reg_dry_mesure.date_ms > REG_MESURE_MAX_MS) {
        reg_live.defaut_externe(R_MESURE);
        reg_live_fin = t;
        reg_live_repos();
        return;
    }
    if (t - reg_dry_mesure.date_ms >= 100UL) reg_dry_lire_mesure();
    t = millis();
    if (t - reg_dry_mesure.date_ms > REG_MESURE_MAX_MS) {
        reg_live.defaut_externe(R_MESURE);
    } else {
        reg_live.actualiser(t, reg_live_contact, reg_dry_mesure);
    }
    // En maintien, une perte persistante de regulation ne doit pas laisser
    // la pompe tourner indefiniment. Le maintien normal reste sans duree.
    if (reg_live.etat == R_MAINTIEN) {
        const int32_t p = (reg_dry_mesure.h + reg_dry_mesure.m) / 2;
        const bool hors = p < reg_live.consigne - 200L || p > reg_live.consigne + 200L;
        if (hors) {
            if (!reg_live_recherche_active) {
                reg_live_recherche_active = true;
                reg_live_recherche = t;
            } else if (t - reg_live_recherche >= 60000UL) {
                reg_live.defaut_externe(R_TIMEOUT_MONTEE);
            }
        } else reg_live_recherche_active = false;
    }
    reg_live_appliquer(t);
    if (reg_live.actif()) wdt_reset();
    else reg_live_fin = t;
}

static void reg_live_stop() {
    if (!reg_live.actif()) return; // ne jamais effacer un defaut
    reg_live_pompe_off();
    reg_live.arreter(millis());
    reg_live_actualiser();
}

static void reg_live_statut(const char *id) {
    const uint32_t t = millis();
    const bool valide = reg_dry_mesure.valides && t - reg_dry_mesure.date_ms <= REG_MESURE_MAX_MS;
    const long p = valide ? (long)((reg_dry_mesure.h + reg_dry_mesure.m) / 2) : 0L;
    // Le bit pompe est un echantillon du niveau PD4, pas une mesure de debit.
    // Les bits vannes sont les latches, non des retours de position.
    const uint8_t masque = ((PORTD >> 4) & 14) | ((PIND & _BV(PD4)) ? 1 : 0);
    char perte[16];
    if (reg_live.perte_disponible) snprintf(perte, sizeof(perte), "%ld", (long)reg_live.perte);
    else strcpy(perte, "-");
    const unsigned long ecoule = reg_live.etat == R_ATTENTE ? 0UL :
        (unsigned long)((reg_live.actif() ? t : reg_live_fin) - reg_live_debut) / 1000UL;
    char rep[136];
    snprintf(rep, sizeof(rep), "REG_RUN_ETAT,%s,%s,%s,%s,%u,%u,%u,%ld,%u,%s,%ld,%ld,%s,%lu",
        id, reg_live_operation, reg_live.etat == R_ATTENTE ? "-" : reg_live.multipalier() ? "M" : reg_live_etancheite ? "E" : "R",
        reg_nom_etat(reg_live.etat), (unsigned int)reg_masque(reg_live.demande),
        (unsigned int)masque, (unsigned int)reg_live_duty, p, (unsigned int)valide,
        reg_nom_defaut(reg_live.defaut), (long)reg_live.consigne, (long)reg_live.limite, perte, ecoule);
    envoyer_regulation(rep);
}

static void traiter_reg_live(char **champs, uint8_t n) {
    const char *nom = champs[0], *id = champs[1];
    const bool multi = !strcmp(nom,"REG_RUN_MULTI");
    const bool suivant = !strcmp(nom,"REG_RUN_NEXT");
    const bool depart = multi || !strcmp(nom,"REG_RUN_START") || !strcmp(nom,"REG_RUN_LEAK");
    const bool statut = !strcmp(nom,"REG_RUN_STATUS");
    const bool stop = !strcmp(nom,"REG_RUN_STOP");
    const bool reset = !strcmp(nom,"REG_RUN_RESET");
    if (!depart && !suivant && !statut && !stop && !reset) { refus_regulation(id,"INCONNUE"); return; }
    if (n != ((depart || suivant) ? 4 : 2)) { refus_regulation(id,"PARAMETRES"); return; }
    uint32_t seq = 0;
    for (uint8_t i=0;i<8;++i) seq = (seq<<4) | (uint8_t)chiffre_hex(id[i]);
    const bool nouveau = !reg_live_id_connu || seq > reg_live_id;
    if (nouveau) { reg_live_id_connu = true; reg_live_id = seq; }
    reg_live_actualiser();
    // STOP prioritaire meme si l'identifiant est ancien.
    if (stop) { reg_live_stop(); reg_dry_ack(id); return; }
    if (!nouveau) { refus_regulation(id,"ID_REUTILISE"); return; }
    if (man_autorise || reg_dry.actif() || simulation_active()) {
        refus_regulation(id,"BANC_OCCUPE"); return;
    }
    if (statut) {
        if (reg_live.actif()) reg_live_contact = millis();
        else reg_dry_lire_mesure();
        reg_live_statut(id);
        return;
    }
    if (reset) {
        reg_dry_lire_mesure();
        const uint32_t t = millis();
        if (!reg_live.reinitialiser(t,t,reg_dry_mesure)) {
            refus_regulation(id,"RESET_INTERDIT"); return;
        }
        reg_live_repos();
        reg_live_recherche_active = false;
        strcpy(reg_live_operation, "-");
        reg_dry_ack(id);
        return;
    }
    if (suivant) {
        if (!reg_live.multipalier() || reg_live.etat != R_MAINTIEN
            || strcmp(champs[2],reg_live_operation)) {
            refus_regulation(id,"PALIER_NON_PRET"); return;
        }
        unsigned long cible;
        if (!lire_entier_regulation(champs[3],5,30000UL,cible)
            || cible > (unsigned long)reg_live.limite) {
            refus_regulation(id,"CONSIGNE"); return;
        }
        const uint32_t t=millis();
        if (t-reg_dry_mesure.date_ms>REG_MESURE_MAX_MS) {
            reg_live.defaut_externe(R_MESURE);
            reg_live_fin=t; reg_live_repos();
            refus_regulation(id,"PRESSION_OU_MESURE"); return;
        }
        const bool ok=reg_live.changer_palier((int32_t)cible,t,reg_live_contact,reg_dry_mesure);
        reg_live_recherche_active=false;
        reg_live_appliquer(t);
        if (!reg_live.actif()) reg_live_fin=t;
        if (!ok) { refus_regulation(id,"PALIER_NON_PRET"); return; }
        wdt_reset();
        reg_dry_ack(id); return;
    }
    if (reg_live.etat != R_ATTENTE || strcmp(man_defaut,"-") || man_pause) {
        refus_regulation(id,"BANC_OCCUPE_OU_DEFAUT"); return;
    }
    unsigned long cible, branche;
    if (!lire_entier_regulation(champs[2],5,30000UL,cible)
        || !lire_entier_regulation(champs[3],5,30000UL,branche)
        || (branche != 20000UL && branche != 30000UL) || cible > branche) {
        refus_regulation(id,"CONSIGNE"); return;
    }
    reg_dry_lire_mesure();
    const uint32_t t = millis();
    if (!reg_live.demarrer((int32_t)cible,(int32_t)branche,!strcmp(nom,"REG_RUN_LEAK"),
                           t,t,reg_dry_mesure,multi)) {
        refus_regulation(id,"PRESSION_OU_MESURE"); return;
    }
    reg_live_contact = reg_live_debut = reg_live_fin = t;
    strcpy(reg_live_operation, id);
    reg_live_etancheite = !strcmp(nom,"REG_RUN_LEAK");
    reg_live_recherche_active = false;
    reg_live_vannes = 0;
    reg_live_vannes_depuis = t;
    wdt_enable(WDTO_2S);
    reg_live_appliquer(t);
    wdt_reset();
    reg_dry_ack(id);
}

static void man_ecrire(uint8_t masque) {
    // Une seule sortie, jamais de combinaison. Conserver PD0..PD3.
    if (masque != 1 && masque != 2 && masque != 4 && masque != 8) masque = 0;
    PORTD = (PORTD & 0x0F) | (masque << 4);
}

static void man_desactiver(const char *defaut) {
    man_ecrire(0);
    if (man_sortie) { man_fin = millis(); man_pause = true; }
    man_sortie = 0;
    man_autorise = false;
    wdt_disable();
    if (defaut) man_defaut = defaut;
}

static bool man_atmosphere(uint32_t t) {
    return reg_dry_mesure.valides && t - reg_dry_mesure.date_ms <= 250UL
        && reg_dry_mesure.h >= -200 && reg_dry_mesure.h <= 200
        && reg_dry_mesure.m >= -200 && reg_dry_mesure.m <= 200
        && reg_dry_mesure.h - reg_dry_mesure.m <= 300
        && reg_dry_mesure.m - reg_dry_mesure.h <= 300;
}

static void man_off(uint32_t t) {
    man_ecrire(0);
    if (man_sortie) { man_fin = t; man_pause = true; }
    man_sortie = 0;
}

static void man_actualiser() {
    if (!man_autorise) {
        if (!reg_live.actif()) man_ecrire(0);
        if (man_pause && (uint32_t)millis() - man_fin >= MAN_PAUSE_MS) man_pause = false;
        return;
    }
    uint32_t t = millis();
    if (t - man_contact >= MAN_CONTACT_MS) { man_desactiver("UART"); return; }
    if (t - man_debut >= MAN_SESSION_MS) { man_desactiver(nullptr); return; }
    if (man_sortie && t - man_pulse >= MAN_IMPULSION_MS) man_off(t);
    if (man_pause && t - man_fin >= MAN_PAUSE_MS) man_pause = false;
    if (t - reg_dry_mesure.date_ms > 250UL) { man_desactiver("MESURE_PERIMEE"); return; }
    if (t - reg_dry_mesure.date_ms >= 100UL) reg_dry_lire_mesure();
    t = millis();
    if (!man_atmosphere(t)) { man_desactiver("PRESSION_OU_MESURE"); return; }
    if (t - man_contact >= MAN_CONTACT_MS) { man_desactiver("UART"); return; }
    if (t - man_debut >= MAN_SESSION_MS) { man_desactiver(nullptr); return; }
    if (man_sortie && t - man_pulse >= MAN_IMPULSION_MS) man_off(t);
    man_ecrire(man_sortie);
    // Le watchdog est nourri seulement apres les controles.
    wdt_reset();
}

static void man_statut(const char *id) {
    const uint32_t t = millis();
    const char *etat = strcmp(man_defaut, "-") ? "DEFAUT" :
        !man_autorise ? "VERROUILLE" : man_sortie ? "ACTIF" : "AUTORISE";
    unsigned long reste = 0;
    if (man_sortie && t - man_pulse < MAN_IMPULSION_MS)
        reste = MAN_IMPULSION_MS - (t - man_pulse);
    char rep[96];
    const bool valide = reg_dry_mesure.valides && t - reg_dry_mesure.date_ms <= 250UL;
    const long pression = valide ? (long)((reg_dry_mesure.h + reg_dry_mesure.m)/2) : 0L;
    // Le masque applique indique le latch PORTD, pas un retour electrique.
    snprintf(rep, sizeof(rep), "MAN_ETAT,%s,%s,%u,%u,%lu,%ld,%u,%s", id, etat,
        (unsigned int)man_sortie, (unsigned int)((PORTD >> 4) & 15),
        reste, pression, (unsigned int)valide, man_defaut);
    envoyer_regulation(rep);
}

static void traiter_manuel(char **champs, uint8_t n) {
    const char *nom = champs[0], *id = champs[1];
    if (n != 2) { refus_regulation(id, "PARAMETRES"); return; }
    // Diagnostic en lecture seule : ne renouvelle ni l'autorisation
    // ni le heartbeat. MCUSR est sauve avant main() dans .init3.
    if (!strcmp(nom, "MAN_DIAG")) {
        char rep[80];
        snprintf(rep, sizeof(rep), "MAN_DIAG_ETAT,%s,V1_7,%u,%lu,%u,%u,%u,%u,%u,%u,%u",
                 id, (unsigned int)man_cause_reset, (unsigned long)millis(),
                 (unsigned int)DDRD, (unsigned int)PORTD,
                 (unsigned int)man_irq_boot, (unsigned int)PCICR,
                 (unsigned int)PCMSK3, (unsigned int)EIMSK, (unsigned int)TIMSK1);
        envoyer_regulation(rep);
        return;
    }
    uint32_t seq = 0;
    for (uint8_t i=0; i<8; ++i) seq = (seq << 4) | (uint8_t)chiffre_hex(id[i]);
    const bool nouveau = !man_id_connu || seq > man_dernier_id;
    if (nouveau) { man_id_connu = true; man_dernier_id = seq; }
    man_actualiser();
    // L'arret valide par CRC reste prioritaire, meme avec ID ancien.
    if (!strcmp(nom, "MAN_STOP")) {
        if (reg_live.actif()) reg_live_stop();
        else man_desactiver(nullptr);
        reg_dry_ack(id); return;
    }
    if (!strcmp(nom, "MAN_OFF")) {
        if (reg_live.actif()) { refus_regulation(id,"REGULATION_ACTIVE"); return; }
        man_off(millis()); reg_dry_ack(id); return;
    }
    if (!nouveau) { refus_regulation(id, "ID_REUTILISE"); return; }
    if (!strcmp(nom, "MAN_STATUS")) {
        if (reg_live.actif()) { refus_regulation(id,"REGULATION_ACTIVE"); return; }
        if (man_autorise) man_contact = millis();
        else if (!reg_dry.actif() && !simulation_active()) reg_dry_lire_mesure();
        man_statut(id); return;
    }
    if (reg_live.actif() || reg_dry.actif() || simulation_active()) {
        refus_regulation(id, "BANC_OCCUPE"); return;
    }
    if (!strcmp(nom, "MAN_RESET")) {
        if (man_autorise) { refus_regulation(id, "RESET_INTERDIT"); return; }
        reg_dry_lire_mesure();
        if (!man_atmosphere(millis())) { refus_regulation(id, "PRESSION_OU_MESURE"); return; }
        man_defaut = "-"; reg_dry_ack(id); return;
    }
    if (!strcmp(nom, "MAN_ARM")) {
        if (reg_live.etat == R_DEFAUT) { refus_regulation(id,"DEFAUT_REGULATION"); return; }
        if (man_autorise) { refus_regulation(id, "DEJA_AUTORISE"); return; }
        if (strcmp(man_defaut, "-")) { refus_regulation(id, "DEFAUT"); return; }
        reg_dry_lire_mesure();
        const uint32_t t = millis();
        if (!man_atmosphere(t)) { refus_regulation(id, "PRESSION_OU_MESURE"); return; }
        man_ecrire(0);
        if (man_pause) { refus_regulation(id, "PAUSE_ACTIVE"); return; }
        man_sortie = 0;
        man_debut = man_contact = t;
        man_autorise = true;
        wdt_enable(WDTO_2S);
        wdt_reset();
        reg_dry_ack(id); return;
    }
    uint8_t sortie = 0;
    if (!strcmp(nom, "MAN_POMPE")) sortie = 1;
    else if (!strcmp(nom, "MAN_EV1")) sortie = 2;
    else if (!strcmp(nom, "MAN_EV2")) sortie = 4;
    else if (!strcmp(nom, "MAN_EV3")) sortie = 8;
    else { refus_regulation(id, "INCONNUE"); return; }
    if (!man_autorise) { refus_regulation(id, "NON_AUTORISE"); return; }
    if (man_sortie || man_pause) { refus_regulation(id, "SORTIE_OU_PAUSE_ACTIVE"); return; }
    const uint32_t t = millis();
    if (!man_atmosphere(t)) { man_desactiver("PRESSION_OU_MESURE"); refus_regulation(id, "PRESSION_OU_MESURE"); return; }
    man_pulse = t;
    man_sortie = sortie;
    man_ecrire(sortie);
    reg_dry_ack(id);
}

static void traiter_regulation_diagnostic(
    const char *commande
) {
    char copie[96];

    size_t taille = strlen(commande);

    if (
        !taille ||
        taille >= sizeof(copie)
    ) {
        erreur_regulation("LONGUEUR");
        return;
    }

    memcpy(
        copie,
        commande,
        taille + 1
    );

    char *etoile = strchr(copie, '*');

    if (
        !etoile ||
        strlen(etoile + 1) != 4
    ) {
        erreur_regulation("CRC_FORMAT");
        return;
    }

    uint16_t crc_recu = 0;

    for (uint8_t i = 1; i <= 4; ++i) {

        int8_t h = chiffre_hex(etoile[i]);

        if (h < 0) {

            erreur_regulation("CRC_FORMAT");

            return;
        }

        crc_recu = (uint16_t)(
            (crc_recu << 4) |
            (uint16_t)h
        );
    }

    *etoile = '\0';

    if (crc_regulation(copie) != crc_recu) {

        erreur_regulation("CRC");

        return;
    }

    char *champs[4];

    uint8_t n = 1;

    champs[0] = copie;

    if (!*copie) {

        erreur_regulation("CHAMPS");

        return;
    }

    for (char *p = copie; *p; ++p) {

        if (*p == ',') {

            if (
                p == champs[n - 1] ||
                !p[1] ||
                n >= 4
            ) {
                erreur_regulation("CHAMPS");
                return;
            }

            *p = '\0';

            champs[n++] = p + 1;

        } else if (
            !(
                (*p >= 'A' && *p <= 'Z') ||
                (*p >= '0' && *p <= '9') ||
                *p == '_' ||
                *p == '-'
            )
        ) {
            erreur_regulation("CHAMPS");
            return;
        }
    }

    if (
        n < 2 ||
        strlen(champs[1]) != 8
    ) {
        erreur_regulation("ID");
        return;
    }

    for (uint8_t i = 0; i < 8; ++i) {

        if (
            chiffre_hex(champs[1][i]) < 0
        ) {
            erreur_regulation("ID");
            return;
        }
    }

    const char *nom = champs[0];
    const char *id = champs[1];

    // ======================================
    // COMMANDES SIMULATION
    // ======================================

    if (!strncmp(nom, "MAN_", 4)) {
        traiter_manuel(champs, n); return;
    }

    if (!strncmp(nom, "REG_RUN_", 8)) {
        traiter_reg_live(champs,n); return;
    }

    if (!strncmp(nom, "REG_DRY_", 8)) {
        if (reg_live.actif()) { refus_regulation(id,"REGULATION_ACTIVE"); return; }
        if (man_autorise) { refus_regulation(id, "MANUEL_AUTORISE"); return; }
        traiter_reg_dry(champs, n);
        return;
    }

    if (!strncmp(nom, "SIM_", 4)) {
        if ((reg_live.actif() || reg_dry.actif() || man_autorise) && (!strcmp(nom, "SIM_START") ||
            !strcmp(nom, "SIM_ETANCHEITE_START"))) {
            simulation_ack(id, "REG_DIAGNOSTIC_ACTIF");
            return;
        }

        traiter_simulation(champs, n);

        return;
    }

    // Auto-test local du noyau, sans pression ni ecriture GPIO.
    if (!strcmp(nom, "REG_TEST")) {
        if (reg_live.actif() || reg_dry.actif()) { refus_regulation(id,"BANC_OCCUPE"); return; }
        if (man_autorise) { refus_regulation(id, "MANUEL_AUTORISE"); return; }
        if (n != 2) { refus_regulation(id, "PARAMETRES"); return; }
        if (simulation_active()) { refus_regulation(id, "SIMULATION_ACTIVE"); return; }
        const char *resultat = tester_regulation_reelle();
        if (!strcmp(resultat,"OK")) resultat=tester_multipaliers();
        char rep[80];
        snprintf(rep, sizeof(rep), "REG_TEST_RESULT,%s,%s", id, resultat);
        envoyer_regulation(rep);
        return;
    }

    // ======================================
    // ANCIEN PROTOCOLE INACTIF (DUREE != BRANCHE)
    // ======================================

    if (
        !strcmp(nom, "REG_START") ||
        !strcmp(nom, "ETANCHEITE_START")
    ) {

        unsigned long consigne;
        unsigned long duree;

        if (n != 4) {

            refus_regulation(
                id,
                "PARAMETRES"
            );

            return;
        }

        if (
            !lire_entier_regulation(
                champs[2],
                5,
                30000UL,
                consigne
            )
        ) {
            refus_regulation(
                id,
                "CONSIGNE"
            );

            return;
        }

        if (
            !lire_entier_regulation(
                champs[3],
                4,
                3600UL,
                duree
            ) ||
            !duree
        ) {
            refus_regulation(id, "DUREE");
            return;
        }

        refus_regulation(
            id,
            "UTILISER_REG_RUN"
        );

        return;
    }

    // ======================================
    // COMMANDES PHYSIQUES DE DIAGNOSTIC
    // ======================================

    if (
        !strcmp(nom, "REG_STATUS") ||
        !strcmp(nom, "REG_STOP") ||
        !strcmp(nom, "REG_RESET")
    ) {

        if (n != 2) {

            refus_regulation(
                id,
                "PARAMETRES"
            );

            return;
        }

        if (!strcmp(nom, "REG_STATUS")) {

            char reponse[80];

            snprintf(
                reponse,
                sizeof(reponse),
                "REG_ETAT,%s,-,-,DIAGNOSTIC,0,-",
                id
            );

            envoyer_regulation(reponse);

        } else if (!strcmp(nom, "REG_STOP") && reg_live.actif()) {
            reg_live_stop();
            reg_dry_ack(id);
        } else {
            refus_regulation(id, "AUCUNE_OPERATION");
        }

        return;
    }

    refus_regulation(id, "INCONNUE");
}

// ==========================================
// RECEPTION DES COMMANDES UART
// ==========================================

char tampon_commande[96];

uint8_t longueur_commande = 0;

bool commande_trop_longue = false;
bool commande_invalide = false;
bool commande_cr_recu = false;

void traiter_commande(
    const char *commande
) {

    if (
        strchr(commande, '*') ||
        !strncmp(commande, "SIM_", 4) ||
        !strncmp(commande, "MAN_", 4) ||
        !strncmp(commande, "REG_", 4) ||
        !strncmp(commande, "ETANCHEITE_", 11)
    ) {
        traiter_regulation_diagnostic(commande);

        return;
    }

    // Mise a zero Honeywell.

    if (
        strcmp(
            commande,
            "ZERO_HONEYWELL"
        ) == 0
    ) {
        if (man_autorise) { Serial.println("ZERO_ERREUR,MANUEL_AUTORISE"); return; }
        if (reg_live.actif()) { Serial.println("ZERO_ERREUR,REGULATION_ACTIVE"); return; }
        if (reg_dry.actif()) { Serial.println("ZERO_ERREUR,REG_DIAGNOSTIC_ACTIF"); return; }
        if (simulation_active()) {

            Serial.println(
                "ZERO_ERREUR,SIMULATION_ACTIVE"
            );

            return;
        }

        effectuer_zero_Honeywell();

        return;
    }

    // Mise a zero MPX2050DP.

    if (
        strcmp(
            commande,
            "ZERO_MPX"
        ) == 0
    ) {
        if (man_autorise) { Serial.println("ZERO_MPX_ERREUR,MANUEL_AUTORISE"); return; }
        if (reg_live.actif()) { Serial.println("ZERO_MPX_ERREUR,REGULATION_ACTIVE"); return; }
        if (reg_dry.actif()) { Serial.println("ZERO_MPX_ERREUR,REG_DIAGNOSTIC_ACTIF"); return; }
        if (simulation_active()) {

            Serial.println(
                "ZERO_MPX_ERREUR,SIMULATION_ACTIVE"
            );

            return;
        }

        effectuer_zero_MPX();

        return;
    }

    Serial.println(
        "CMD_ERREUR,INCONNUE"
    );
}

// ==========================================
// LECTURE DU PORT UART
// ==========================================

void recevoir_commandes_UART() {

    while (Serial.available() > 0) {

        char caractere =
            (char)Serial.read();

        if (caractere == '\r') {

            if (commande_cr_recu) {

                commande_invalide = true;
            }

            commande_cr_recu = true;

            continue;
        }

        if (caractere == '\n') {

            if (commande_invalide) {

                Serial.println(
                    "CMD_ERREUR,CARACTERE"
                );

            } else if (commande_trop_longue) {

                Serial.println(
                    "CMD_ERREUR,LONGUEUR"
                );

            } else if (longueur_commande > 0) {

                tampon_commande[
                    longueur_commande
                ] = '\0';

                traiter_commande(
                    tampon_commande
                );
            }

            longueur_commande = 0;
            commande_trop_longue = false;
            commande_invalide = false;
            commande_cr_recu = false;

            continue;
        }

        if (
            commande_cr_recu ||
            (uint8_t)caractere < 32 ||
            (uint8_t)caractere > 126
        ) {
            commande_invalide = true;
        }

        if (
            commande_trop_longue ||
            commande_invalide
        ) {
            continue;
        }

        if (
            longueur_commande <
            sizeof(tampon_commande) - 1
        ) {

            tampon_commande[
                longueur_commande++
            ] = caractere;

        } else {

            commande_trop_longue = true;
        }
    }
}

// ==========================================
// ENVOI DES MESURES PHYSIQUES REELLES
// AUCUNE PRESSION SIMULEE DANS MES
// ==========================================

void envoyer_mesures(
    MesureCapteur honeywell,
    MesureCapteur mpx
) {

    Serial.println(
        "ATMEGA1284_READY"
    );

    long pression_h =
        lroundf(
            honeywell.pression * 100.0f
        );

    long pression_mpx = 0;

    if (mpx.valide) {

        pression_mpx =
            lroundf(
                mpx.pression * 100.0f
            );
    }

    Serial.print("MES,");

    Serial.print(honeywell.adc);
    Serial.print(",");

    Serial.print(pression_h);
    Serial.print(",");

    Serial.print(
        honeywell.valide ? 1 : 0
    );

    Serial.print(",");

    Serial.print(mpx.adc);
    Serial.print(",");

    Serial.print(pression_mpx);
    Serial.print(",");

    Serial.println(
        mpx.valide ? 1 : 0
    );
}

// ==========================================
// GESTION DES SORTIES PHYSIQUES - V1.2
// Initialisation au repos avant toute commande.
// ==========================================

const uint8_t SORTIE_POMPE = PD4;
const uint8_t SORTIE_EV1 = PD5;
const uint8_t SORTIE_EV2 = PD6;
const uint8_t SORTIE_EV3 = PD7;

const uint8_t MASQUE_SORTIES_PHYSIQUES =
    _BV(SORTIE_POMPE) |
    _BV(SORTIE_EV1) |
    _BV(SORTIE_EV2) |
    _BV(SORTIE_EV3);

void arreter_sorties_physiques()
{
    PORTD &= ~MASQUE_SORTIES_PHYSIQUES;
}

void initialiser_sorties_physiques()
{
    // Etat bas avant configuration des broches en sortie.
    arreter_sorties_physiques();
    DDRD |= MASQUE_SORTIES_PHYSIQUES;
    arreter_sorties_physiques();
}

// ==========================================
// INITIALISATION
// ==========================================

void setup() {

    initialiser_sorties_physiques();
    reg_live_repos();
    man_irq_boot = (man_cause_reset & _BV(WDRF)) &&
        man_irq_magic == 0xA73DU && man_irq_inverse == 0x58C2U;
    man_irq_magic = 0;
    man_irq_inverse = 0;
    if (man_irq_boot) man_defaut = "IRQ_INATTENDUE";
    else if (man_cause_reset & _BV(WDRF)) man_defaut = "WATCHDOG";
    else if (man_cause_reset == 0) man_defaut = "RESET_SANS_CAUSE";

    DDRB &= ~(1 << DDB0);
    PORTB &= ~(1 << PB0);

    Serial.begin(UART_BAUDRATE);

    initialiser_ADC();

    charger_zero_Honeywell();
    charger_zero_MPX();
}

// ==========================================
// BOUCLE PRINCIPALE
// ==========================================

void loop() {

    man_actualiser();
    recevoir_commandes_UART();

    actualiser_simulation();

    actualiser_filtre_MPX();

    reg_dry_actualiser();
    reg_live_actualiser();
    // Les modes manuel et regulation physique sont mutuellement exclusifs.
    man_actualiser();

    unsigned long maintenant = millis();

    if (
        maintenant - dernier_envoi >=
        INTERVALLE_MESURE
    ) {

        dernier_envoi = maintenant;

        MesureCapteur honeywell =
            mesurer_Honeywell();

        MesureCapteur mpx =
            mesurer_MPX();

        envoyer_mesures(
            honeywell,
            mpx
        );
    }
}