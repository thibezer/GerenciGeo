<?php
/**
 * GerenciGeo Cloud Hub & REST API
 * Conecta o Frontend diretamente ao MySQL da Hostinger para funcionamento 100% autônomo na nuvem.
 */

declare(strict_types=1);

set_exception_handler(function (Throwable $e) {
    http_response_code(500);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode([
        'error' => 'Erro interno do servidor: ' . $e->getMessage(),
        'file' => basename($e->getFile()),
        'line' => $e->getLine()
    ], JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
    exit;
});

// 1. Headers CORS & Resposta Preflight
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, Authorization, X-Requested-With, X-GerenciGeo-Key, X-Share-Pin');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit(0);
}

// 2. Configurações de Conexão com o Banco de Dados MySQL
// Segredos: variável de ambiente > arquivo gerencigeo_config.php FORA da pasta pública (um nível acima, retorna um
// array) > padrão abaixo. A senha do banco não tem padrão: sem o arquivo ou a variável, a conexão falha.
$GLOBALS['gg_cfg'] = (static function (): array {
    $arquivo = dirname(__DIR__) . '/gerencigeo_config.php';
    if (is_file($arquivo)) {
        $cfg = include $arquivo;
        if (is_array($cfg)) return $cfg;
    }
    return [];
})();
function ggCfg(string $chave, string $padrao): string {
    $env = getenv($chave);
    if ($env !== false && $env !== '') return $env;
    $v = $GLOBALS['gg_cfg'][$chave] ?? '';
    return (is_string($v) && $v !== '') ? $v : $padrao;
}
define('DB_NAME', ggCfg('GERENCIGEO_DB_NAME', 'u941736878_gerencigeo'));
define('DB_USER', ggCfg('GERENCIGEO_DB_USER', 'u941736878_thiago_geo'));
define('DB_PASS', ggCfg('GERENCIGEO_DB_PASS', ''));
// Chave do formato antigo (AES-CBC). Continua existindo só para LER senhas GOV gravadas antes do AES-GCM.
define('APP_SECRET_KEY', 'G3renciGeo_Cloud_Secret_Key_2026_Salt!');

$storageDir = __DIR__ . '/dados_publicos';
if (!file_exists($storageDir)) {
    @mkdir($storageDir, 0755, true);
}

/**
 * Retorna uma instância PDO conectada ao MySQL
 */
function getDb(): PDO {
    static $pdo = null;
    if ($pdo !== null) {
        return $pdo;
    }

    $hosts = ['localhost', '127.0.0.1', 'srv1180.hstgr.io'];
    $lastError = null;

    foreach ($hosts as $host) {
        try {
            $dsn = "mysql:host={$host};port=3306;dbname=" . DB_NAME . ";charset=utf8mb4";
            $pdo = new PDO($dsn, DB_USER, DB_PASS, [
                PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES   => false,
            ]);
            ensureSchema($pdo);
            return $pdo;
        } catch (PDOException $e) {
            $lastError = $e;
        }
    }

    http_response_code(500);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode([
        'error' => 'Falha ao conectar com o banco de dados MySQL na Hostinger.',
        'details' => $lastError ? $lastError->getMessage() : 'Host inacessível'
    ], JSON_UNESCAPED_UNICODE);
    exit;
}

/**
 * Adiciona uma coluna com segurança se não existir
 */
function addColumnSafe(PDO $pdo, string $table, string $column, string $typeDef): void {
    try {
        $pdo->exec("ALTER TABLE `{$table}` ADD `{$column}` {$typeDef}");
    } catch (Exception $e) {
        // Já existe ou erro tolerável
    }
}

/**
 * Criação e migração idempotente de tabelas
 */
function ensureSchema(PDO $pdo): void {
    static $checked = false;
    if ($checked) return;

    $queries = [
        "CREATE TABLE IF NOT EXISTS pessoas (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(255) NOT NULL,
            cpf_cnpj VARCHAR(32) UNIQUE,
            rg VARCHAR(32),
            genero VARCHAR(10) DEFAULT 'M',
            nacionalidade VARCHAR(100),
            profissao VARCHAR(150),
            estado_civil VARCHAR(50),
            regime_bens VARCHAR(100),
            endereco_completo TEXT,
            nome_conjuge VARCHAR(255),
            cpf_conjuge VARCHAR(32),
            rg_conjuge VARCHAR(32),
            genero_conjuge VARCHAR(10),
            nacionalidade_conjuge VARCHAR(100),
            profissao_conjuge VARCHAR(150),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS profissionais (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(255) NOT NULL,
            registro VARCHAR(100),
            codigo_credenciado VARCHAR(100),
            contador_m INT DEFAULT 0,
            contador_p INT DEFAULT 0,
            contador_v INT DEFAULT 0,
            endereco TEXT,
            nacionalidade VARCHAR(100) DEFAULT 'brasileiro(a)',
            formacao VARCHAR(150),
            cpf VARCHAR(32),
            rg VARCHAR(32),
            conselho VARCHAR(50),
            endereco_residencial TEXT,
            telefone VARCHAR(50),
            email VARCHAR(150),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS clientes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            pessoa_id INT NOT NULL,
            profissional_id INT NULL,
            data_nascimento_fundacao DATE NULL,
            email VARCHAR(150),
            telefone VARCHAR(50),
            cidade VARCHAR(100),
            estado VARCHAR(50),
            cep VARCHAR(20),
            sexo VARCHAR(10) DEFAULT 'M',
            senha_gov VARCHAR(255),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS cliente_documentos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            cliente_id INT NOT NULL,
            tipo_documento VARCHAR(50) NOT NULL,
            numero_documento VARCHAR(100),
            orgao_emissor VARCHAR(50),
            data_emissao DATE,
            data_validade DATE,
            caminho_arquivo VARCHAR(255),
            nome_arquivo_original VARCHAR(255),
            tamanho_bytes INT,
            mime_type VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS cliente_acesso_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            id_cliente INT NOT NULL,
            tipo_dado VARCHAR(50) NOT NULL,
            acao VARCHAR(100) NOT NULL,
            usuario VARCHAR(100) DEFAULT 'Operador Cloud',
            ip_origem VARCHAR(50),
            data_acesso TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (id_cliente) REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS cliente_historico_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            id_cliente INT NOT NULL,
            campo_alterado VARCHAR(100) NOT NULL,
            valor_antigo TEXT NULL,
            valor_novo TEXT NULL,
            data_alteracao DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (id_cliente) REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS cliente_exclusoes_log (
            id INT AUTO_INCREMENT PRIMARY KEY,
            cliente_id INT NOT NULL,
            nome VARCHAR(255) NULL,
            documento_mascarado VARCHAR(32) NULL,
            usuario VARCHAR(100) NULL,
            qtd_acessos_sensiveis INT DEFAULT 0,
            qtd_propriedades_desvinculadas INT DEFAULT 0,
            data_exclusao DATETIME DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS propriedades (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(255) NULL,
            nome_propriedade VARCHAR(255) NULL,
            codigo_car VARCHAR(100),
            codigo_ccir VARCHAR(100),
            municipio VARCHAR(100),
            comarca VARCHAR(100),
            uf VARCHAR(10) DEFAULT 'SP',
            cns_ri VARCHAR(16) NULL,
            oficio_ri VARCHAR(100) NULL,
            area_total_ha DECIMAL(12,4) DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS cartorios_ri (
            id INT AUTO_INCREMENT PRIMARY KEY,
            cns VARCHAR(16) NOT NULL,
            oficio VARCHAR(100) NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_cartorios_ri_cns (cns)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS municipio_cartorios (
            id INT AUTO_INCREMENT PRIMARY KEY,
            municipio VARCHAR(150) NOT NULL,
            uf VARCHAR(10) NOT NULL,
            cns VARCHAR(16) NOT NULL DEFAULT '',
            oficio VARCHAR(100) NOT NULL DEFAULT '',
            cartorio VARCHAR(255) NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_municipio_uf_cns (municipio, uf, cns)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS propriedade_proprietarios (
            id INT AUTO_INCREMENT PRIMARY KEY,
            propriedade_id INT NOT NULL,
            cliente_id INT NOT NULL,
            proporcao DECIMAL(5,2) DEFAULT 100,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS propriedade_clientes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            propriedade_id INT NOT NULL,
            cliente_id INT NOT NULL,
            percentual_participacao DECIMAL(5,2) DEFAULT 100
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS desenhos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            propriedade_id INT NOT NULL,
            nome VARCHAR(255) NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS matriculas (
            id INT AUTO_INCREMENT PRIMARY KEY,
            propriedade_id INT NOT NULL,
            desenho_id INT NULL,
            numero VARCHAR(100) NULL,
            numero_matricula VARCHAR(100) NULL,
            livro VARCHAR(50),
            folha VARCHAR(50),
            cartorio VARCHAR(255),
            area_ha DECIMAL(12,4) DEFAULT 0,
            perimetro_m DECIMAL(12,4) DEFAULT 0,
            ccir VARCHAR(50),
            itr VARCHAR(50),
            denominacao VARCHAR(255),
            data_registro DATE,
            caminho_pdf VARCHAR(255),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS matricula_historico (
            id INT AUTO_INCREMENT PRIMARY KEY,
            matricula_id INT NOT NULL,
            ato VARCHAR(50) NOT NULL,
            data_ato DATE,
            descricao TEXT,
            proprietarios_envolvidos TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS levantamentos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nome VARCHAR(255) NULL,
            propriedade_id INT NULL,
            profissional_id INT NULL,
            cliente_id INT NULL,
            responsavel_tecnico VARCHAR(255),
            status VARCHAR(50) DEFAULT 'EM_ANDAMENTO',
            tipo_levantamento VARCHAR(50) DEFAULT 'GEORREFERENCIAMENTO',
            data_inicio DATE,
            fuso_utm INT DEFAULT 22,
            meridiano_central INT DEFAULT -51,
            codigo_compartilhamento VARCHAR(64) UNIQUE,
            pasta_projeto TEXT,
            numero_trt VARCHAR(100),
            data_trt VARCHAR(50),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS levantamento_matriculas (
            id INT AUTO_INCREMENT PRIMARY KEY,
            levantamento_id INT NOT NULL,
            matricula_id INT NOT NULL,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS pontos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            levantamento_id INT NOT NULL,
            matricula_id INT NULL,
            nome_vertice VARCHAR(50) NOT NULL,
            tipo_ponto VARCHAR(10) DEFAULT 'M',
            lat DOUBLE NULL,
            lon DOUBLE NULL,
            este DOUBLE NULL,
            norte DOUBLE NULL,
            altitude DOUBLE NULL,
            alt DOUBLE NULL,
            sigma_x DOUBLE DEFAULT 0,
            sigma_y DOUBLE DEFAULT 0,
            sigma_z DOUBLE DEFAULT 0,
            status_ponto VARCHAR(50) DEFAULT 'CORRIGIDO',
            ordem_caminhamento INT DEFAULT 0,
            origem_homologada INT DEFAULT 0,
            arquivo_origem VARCHAR(255),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS segmentos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            levantamento_id INT NOT NULL,
            matricula_id INT NULL,
            ponto_inicio_id INT NOT NULL,
            ponto_fim_id INT NOT NULL,
            tipo_limite VARCHAR(50) DEFAULT 'Linha Seca',
            tipo_limite_sigef VARCHAR(50) DEFAULT 'LA1',
            confrontante_id INT NULL,
            confrontante_nome VARCHAR(255),
            azimute VARCHAR(50),
            distancia DOUBLE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS confrontantes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            levantamento_id INT NOT NULL,
            pessoa_id INT NOT NULL,
            tipo_limite VARCHAR(100),
            descricao_imovel VARCHAR(255),
            cns_cartorio VARCHAR(50),
            matricula_confrontante VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS confrontante_coproprietarios (
            id INT AUTO_INCREMENT PRIMARY KEY,
            confrontante_id INT NOT NULL,
            pessoa_id INT NULL,
            nome VARCHAR(255) NOT NULL,
            cpf_cnpj VARCHAR(32) NULL,
            rg VARCHAR(32) NULL,
            genero VARCHAR(10) DEFAULT 'M',
            nacionalidade VARCHAR(100) DEFAULT 'brasileiro(a)',
            profissao VARCHAR(150) NULL,
            estado_civil VARCHAR(50) NULL,
            regime_bens VARCHAR(100) NULL,
            endereco_completo TEXT NULL,
            nome_conjuge VARCHAR(255) NULL,
            cpf_conjuge VARCHAR(32) NULL,
            rg_conjuge VARCHAR(32) NULL,
            genero_conjuge VARCHAR(10) DEFAULT 'F',
            nacionalidade_conjuge VARCHAR(100) DEFAULT 'brasileiro(a)',
            profissao_conjuge VARCHAR(150) NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS confrontante_envolvidos_usufruto (
            id INT AUTO_INCREMENT PRIMARY KEY,
            confrontante_id INT NOT NULL,
            pessoa_id INT NULL,
            papel VARCHAR(32) NOT NULL DEFAULT 'DONATARIO',
            nome VARCHAR(255) NOT NULL,
            cpf_cnpj VARCHAR(32) NULL,
            rg VARCHAR(32) NULL,
            rg_orgao VARCHAR(50) NULL,
            rg_uf VARCHAR(10) NULL,
            genero VARCHAR(10) DEFAULT 'M',
            nacionalidade VARCHAR(100) DEFAULT 'brasileiro(a)',
            profissao VARCHAR(150) NULL,
            estado_civil VARCHAR(50) NULL,
            regime_bens VARCHAR(100) NULL,
            endereco_completo TEXT NULL,
            nome_conjuge VARCHAR(255) NULL,
            cpf_conjuge VARCHAR(32) NULL,
            rg_conjuge VARCHAR(32) NULL,
            rg_orgao_conjuge VARCHAR(50) NULL,
            rg_uf_conjuge VARCHAR(10) NULL,
            genero_conjuge VARCHAR(10) DEFAULT 'F',
            nacionalidade_conjuge VARCHAR(100) DEFAULT 'brasileiro(a)',
            profissao_conjuge VARCHAR(150) NULL,
            assina TINYINT DEFAULT 1,
            conjuge_assina TINYINT DEFAULT 1,
            ordem INT DEFAULT 0,
            observacao TEXT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS pendencias (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titulo VARCHAR(255) NOT NULL,
            descricao TEXT,
            prioridade VARCHAR(20) DEFAULT 'MEDIA',
            status VARCHAR(20) DEFAULT 'PENDENTE',
            prazo DATE,
            cliente_id INT NULL,
            propriedade_id INT NULL,
            levantamento_id INT NULL,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            data_conclusao TIMESTAMP NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS configuracoes (
            chave VARCHAR(100) PRIMARY KEY,
            valor TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(100) NOT NULL UNIQUE,
            password VARCHAR(255) NOT NULL,
            role ENUM('admin', 'moderator', 'user') DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reset_password_token VARCHAR(255) NULL,
            reset_password_expires DATETIME NULL,
            is_blocked TINYINT(1) DEFAULT 0,
            profile_image VARCHAR(255) NULL,
            cep VARCHAR(10) NULL,
            logradouro VARCHAR(255) NULL,
            numero VARCHAR(30) NULL,
            complemento VARCHAR(100) NULL,
            bairro VARCHAR(100) NULL,
            cidade VARCHAR(100) NULL,
            estado VARCHAR(10) NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS registros_excluidos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            tabela VARCHAR(50) NOT NULL,
            registro_id INT NOT NULL,
            excluido_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_reg_exc (tabela, registro_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS alteracoes_sigef (
            id INT AUTO_INCREMENT PRIMARY KEY,
            levantamento_id INT NOT NULL,
            planilha_origem VARCHAR(255) NULL,
            codigo_completo VARCHAR(100) NULL,
            campo VARCHAR(100) NULL,
            valor_original TEXT NULL,
            valor_novo TEXT NULL,
            status VARCHAR(50) DEFAULT 'pendente',
            lancado_em DATETIME NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME(3) NULL,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",

        "CREATE TABLE IF NOT EXISTS arquivos_enviados_ia (
            id INT AUTO_INCREMENT PRIMARY KEY,
            sha256 VARCHAR(128) NOT NULL,
            nome_arquivo VARCHAR(255) NOT NULL,
            extensao VARCHAR(32) NULL,
            tamanho_bytes BIGINT DEFAULT 0,
            categoria VARCHAR(50) NOT NULL DEFAULT 'OUTRO',
            tipo_documento VARCHAR(80) NULL,
            entidade_tipo VARCHAR(50) NULL,
            entidade_id INT NULL,
            entidade_nome VARCHAR(255) NULL,
            origem_envio VARCHAR(50) DEFAULT 'IA_CHAT',
            caminho_origem TEXT NULL,
            caminho_arquivado TEXT NULL,
            resumo_extracao TEXT NULL,
            enviado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME(3) NULL,
            INDEX idx_arq_env_sha256 (sha256),
            INDEX idx_arq_env_nome (nome_arquivo),
            INDEX idx_arq_env_ent (entidade_tipo, entidade_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;"
    ];

    foreach ($queries as $sql) {
        try { $pdo->exec($sql); } catch (Exception $e) {}
    }

    try {
        $countUsers = (int)$pdo->query("SELECT COUNT(*) FROM users")->fetchColumn();
        if ($countUsers === 0) {
            $initialHash = password_hash('admin123', PASSWORD_BCRYPT);
            $stmt = $pdo->prepare("INSERT INTO users (name, email, password, role, is_blocked) VALUES (?, ?, ?, 'admin', 0)");
            $stmt->execute(['Administrador', 'admin@gerencigeo.com.br', $initialHash]);
        }
    } catch (Exception $e) {}

    // Deduplicação preventiva em tabelas de vínculos
    try {
        $pdo->exec("DELETE p1 FROM propriedade_proprietarios p1 INNER JOIN propriedade_proprietarios p2 WHERE p1.id < p2.id AND p1.propriedade_id = p2.propriedade_id AND p1.cliente_id = p2.cliente_id");
        $pdo->exec("DELETE p1 FROM propriedade_clientes p1 INNER JOIN propriedade_clientes p2 WHERE p1.id < p2.id AND p1.propriedade_id = p2.propriedade_id AND p1.cliente_id = p2.cliente_id");
    } catch (Exception $eClean) {}

    // Garante colunas de compatibilidade se tabelas antigas existiam no MySQL
    addColumnSafe($pdo, 'propriedades', 'nome', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'propriedades', 'nome_propriedade', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'propriedades', 'codigo_car', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'propriedades', 'codigo_ccir', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'propriedades', 'municipio', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'propriedades', 'comarca', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'propriedades', 'uf', 'VARCHAR(10) DEFAULT "SP"');
    addColumnSafe($pdo, 'propriedades', 'cns_ri', 'VARCHAR(16) NULL');
    addColumnSafe($pdo, 'propriedades', 'oficio_ri', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'propriedades', 'area_total_ha', 'DECIMAL(12,4) DEFAULT 0');
    addColumnSafe($pdo, 'propriedades', 'caminho_arquivo_car', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'propriedades', 'caminho_arquivo_ccir', 'VARCHAR(255) NULL');

    addColumnSafe($pdo, 'desenhos', 'codigo_sigef', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'desenhos', 'area_sigef_ha', 'DECIMAL(12,4) NULL');
    addColumnSafe($pdo, 'desenhos', 'caminho_arquivo_memorial_sigef', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'desenhos', 'caminho_arquivo_mapa_sigef', 'VARCHAR(255) NULL');

    addColumnSafe($pdo, 'matriculas', 'desenho_id', 'INT NULL');
    addColumnSafe($pdo, 'matriculas', 'numero', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'matriculas', 'numero_matricula', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'matriculas', 'area_ha', 'DECIMAL(12,4) DEFAULT 0');
    addColumnSafe($pdo, 'matriculas', 'area_sigef_ha', 'DECIMAL(12,4) NULL');
    addColumnSafe($pdo, 'matriculas', 'perimetro_m', 'DECIMAL(12,4) DEFAULT 0');
    addColumnSafe($pdo, 'matriculas', 'ccir', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'matriculas', 'itr', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'matriculas', 'denominacao', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'matriculas', 'livro_registro', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'matriculas', 'folha_registro', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'matriculas', 'caminho_arquivo_pdf', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'matriculas', 'caminho_arquivo_pdf_limpo', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'matriculas', 'caminho_arquivo_memorial_sigef', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'matriculas', 'caminho_arquivo_mapa_sigef', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'matriculas', 'cri_comarca', 'VARCHAR(150) NULL');
    addColumnSafe($pdo, 'matriculas', 'cri_circunscricao', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'matriculas', 'valor_itr', 'DECIMAL(12,2) NULL');
    addColumnSafe($pdo, 'matriculas', 'georreferenciamento', 'TEXT NULL');
    try {
        $colGeo = $pdo->query("SHOW COLUMNS FROM `matriculas` LIKE 'georreferenciamento'")->fetch();
        if ($colGeo && stripos((string)($colGeo['Type'] ?? ''), 'varchar(50)') !== false) {
            $pdo->exec("ALTER TABLE `matriculas` MODIFY COLUMN `georreferenciamento` TEXT NULL");
        }
    } catch (Exception $eGeo) {}
    addColumnSafe($pdo, 'matriculas', 'matricula_origem_desenho_id', 'INT NULL');
    addColumnSafe($pdo, 'matriculas', 'cnm', 'VARCHAR(64) NULL');
    addColumnSafe($pdo, 'matriculas', 'municipio_localizacao', 'VARCHAR(150) NULL');
    addColumnSafe($pdo, 'matriculas', 'uf_localizacao', 'VARCHAR(10) NULL');
    addColumnSafe($pdo, 'matriculas', 'data_abertura', 'VARCHAR(32) NULL');
    addColumnSafe($pdo, 'matriculas', 'data_emissao_certidao', 'VARCHAR(32) NULL');
    addColumnSafe($pdo, 'matriculas', 'tipo_certidao', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'matriculas', 'onus_ativos', 'TEXT NULL');
    addColumnSafe($pdo, 'matriculas', 'reserva_legal_ha', 'DECIMAL(12,4) NULL');
    addColumnSafe($pdo, 'matriculas', 'confrontantes_estruturados', 'LONGTEXT NULL');

    addColumnSafe($pdo, 'levantamentos', 'nome', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'levantamentos', 'cliente_id', 'INT NULL');
    addColumnSafe($pdo, 'levantamentos', 'responsavel_tecnico', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'levantamentos', 'tipo_levantamento', 'VARCHAR(50) DEFAULT "GEORREFERENCIAMENTO"');
    addColumnSafe($pdo, 'levantamentos', 'fuso_utm', 'INT DEFAULT 22');
    addColumnSafe($pdo, 'levantamentos', 'meridiano_central', 'INT DEFAULT -51');
    addColumnSafe($pdo, 'levantamentos', 'pasta_projeto', 'TEXT NULL');
    addColumnSafe($pdo, 'levantamentos', 'numero_trt', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'levantamentos', 'data_trt', 'VARCHAR(50) NULL');

    addColumnSafe($pdo, 'pontos', 'matricula_id', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'desenho_id', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'ignorar_poligono', 'TINYINT DEFAULT 0');
    addColumnSafe($pdo, 'pontos', 'ordem_caminhamento', 'INT DEFAULT 0');
    addColumnSafe($pdo, 'pontos', 'alt', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'altitude', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'este', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'norte', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'lat_corrigido', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'lon_corrigido', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'alt_corrigido', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'e_original', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'n_original', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'status_ponto', "VARCHAR(50) DEFAULT 'CORRIGIDO'");
    addColumnSafe($pdo, 'pontos', 'origem_homologada', 'INT DEFAULT 0');
    addColumnSafe($pdo, 'pontos', 'ponto_base_id', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'ponto_origem_id', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'metodo_posicionamento', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'pontos', 'codigo_sigef', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'pontos', 'confrontante_id', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'ponto_vizinho', 'TINYINT DEFAULT 0');
    addColumnSafe($pdo, 'pontos', 'dados_vizinho_json', 'LONGTEXT NULL');
    addColumnSafe($pdo, 'pontos', 'sequencia_travada_id', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'nome_original', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'pontos', 'camada_ciclo_vida', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'pontos', 'fuso_utm', 'INT NULL');
    addColumnSafe($pdo, 'pontos', 'hemisferio', 'VARCHAR(10) NULL');
    addColumnSafe($pdo, 'pontos', 'delta_n', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'delta_e', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'delta_h', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'delta_3d', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'n_corrigido', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'e_corrigido', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'alt_corrigido', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'sigma_n', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'sigma_e', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'sigma_z', 'DOUBLE NULL');
    addColumnSafe($pdo, 'pontos', 'arquivo_rinex', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'pontos', 'arquivo_resultado_ppp', 'VARCHAR(255) NULL');

    // Consolida e remove colunas duplicadas legadas de pontos (idempotente)
    try {
        $colsPtStmt = $pdo->query("SHOW COLUMNS FROM `pontos`");
        $colsPt = [];
        while ($rCol = $colsPtStmt->fetch(PDO::FETCH_ASSOC)) {
            $colsPt[$rCol['Field']] = true;
        }
        if (isset($colsPt['sigma_lat'])) {
            $pdo->exec("UPDATE `pontos` SET `sigma_n` = `sigma_lat` WHERE `sigma_n` IS NULL AND `sigma_lat` IS NOT NULL");
            $pdo->exec("ALTER TABLE `pontos` DROP COLUMN `sigma_lat`");
        }
        if (isset($colsPt['sigma_lon'])) {
            $pdo->exec("UPDATE `pontos` SET `sigma_e` = `sigma_lon` WHERE `sigma_e` IS NULL AND `sigma_lon` IS NOT NULL");
            $pdo->exec("ALTER TABLE `pontos` DROP COLUMN `sigma_lon`");
        }
        if (isset($colsPt['sigma_alt'])) {
            $pdo->exec("UPDATE `pontos` SET `sigma_z` = `sigma_alt` WHERE `sigma_z` IS NULL AND `sigma_alt` IS NOT NULL");
            $pdo->exec("ALTER TABLE `pontos` DROP COLUMN `sigma_alt`");
        }
        if (isset($colsPt['status_correcao'])) {
            $pdo->exec("UPDATE `pontos` SET `status_ponto` = 'CORRIGIDO' WHERE `status_correcao` = 'CORRIGIDO' AND (`status_ponto` IS NULL OR `status_ponto` = 'BRUTO')");
            $pdo->exec("ALTER TABLE `pontos` DROP COLUMN `status_correcao`");
        }
    } catch (Exception $ePtMig) {}

    addColumnSafe($pdo, 'segmentos', 'metodo_posicionamento_sigef', "VARCHAR(50) DEFAULT 'PG1'");
    addColumnSafe($pdo, 'segmentos', 'anuencia_assinada', 'TINYINT DEFAULT 0');
    addColumnSafe($pdo, 'segmentos', 'origem_homologada', 'TINYINT DEFAULT 0');

    addColumnSafe($pdo, 'pendencias', 'data_criacao', 'TIMESTAMP DEFAULT CURRENT_TIMESTAMP');

    addColumnSafe($pdo, 'pessoas', 'tipo_pessoa', "VARCHAR(10) DEFAULT 'PF'");
    addColumnSafe($pdo, 'pessoas', 'razao_social', "VARCHAR(255) NULL");
    addColumnSafe($pdo, 'pessoas', 'nome_fantasia', "VARCHAR(255) NULL");
    addColumnSafe($pdo, 'pessoas', 'inscricao_estadual', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'inscricao_municipal', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'representante_legal_id', "INT NULL");
    addColumnSafe($pdo, 'pessoas', 'cnh_numero', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'cnh_categoria', "VARCHAR(10) NULL");
    addColumnSafe($pdo, 'pessoas', 'cnh_validade', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'cnh_orgao_uf', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'rg_orgao', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'rg_uf', "VARCHAR(10) NULL");
    addColumnSafe($pdo, 'pessoas', 'naturalidade', "VARCHAR(100) NULL");
    addColumnSafe($pdo, 'pessoas', 'certidao_casamento_matricula', "VARCHAR(100) NULL");
    addColumnSafe($pdo, 'pessoas', 'rg_orgao_conjuge', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'rg_uf_conjuge', "VARCHAR(10) NULL");
    addColumnSafe($pdo, 'pessoas', 'data_casamento', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'cartorio_casamento', "VARCHAR(255) NULL");
    addColumnSafe($pdo, 'pessoas', 'livro_casamento', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'folha_casamento', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'termo_casamento', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'pessoas', 'bairro', "VARCHAR(100) NULL");
    addColumnSafe($pdo, 'pessoas', 'endereco_sem_numero', "VARCHAR(10) NULL");
    addColumnSafe($pdo, 'pessoas', 'numero_endereco', "VARCHAR(50) NULL");

    addColumnSafe($pdo, 'clientes', 'metadados', "LONGTEXT NULL");
    addColumnSafe($pdo, 'clientes', 'cnh_numero', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'clientes', 'cnh_categoria', "VARCHAR(10) NULL");
    addColumnSafe($pdo, 'clientes', 'cnh_validade', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'clientes', 'cnh_orgao_uf', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'clientes', 'rg_orgao', "VARCHAR(50) NULL");
    addColumnSafe($pdo, 'clientes', 'rg_uf', "VARCHAR(10) NULL");
    addColumnSafe($pdo, 'clientes', 'naturalidade', "VARCHAR(100) NULL");
    addColumnSafe($pdo, 'clientes', 'certidao_casamento_matricula', "VARCHAR(100) NULL");
    addColumnSafe($pdo, 'clientes', 'bairro', "VARCHAR(100) NULL");

    addColumnSafe($pdo, 'cliente_documentos', 'pessoa_id', 'INT NULL');
    addColumnSafe($pdo, 'cliente_documentos', 'numero', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'cliente_documentos', 'uf_emissor', 'VARCHAR(10) NULL');
    addColumnSafe($pdo, 'cliente_documentos', 'categoria_cnh', 'VARCHAR(10) NULL');
    addColumnSafe($pdo, 'cliente_documentos', 'observacoes', 'TEXT NULL');
    addColumnSafe($pdo, 'cliente_documentos', 'arquivo_path', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'cliente_documentos', 'arquivo_nome', 'VARCHAR(255) NULL');

    // endereco_sem_numero nasceu como VARCHAR(10): cortava (ou recusava) qualquer logradouro real
    try {
        $pdo->exec("ALTER TABLE pessoas MODIFY endereco_sem_numero VARCHAR(255) NULL");
    } catch (Exception $e) {}

    addColumnSafe($pdo, 'confrontantes', 'coproprietarios_json', "LONGTEXT NULL");
    addColumnSafe($pdo, 'confrontantes', 'cns_confrontante', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'confrontantes', 'matricula_imovel', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'confrontantes', 'nome_propriedade', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'confrontantes', 'codigo_incra_imovel', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'confrontantes', 'caminho_matricula_pdf', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'confrontantes', 'poligono_wkt', 'LONGTEXT NULL');
    addColumnSafe($pdo, 'confrontantes', 'confrontacoes_json', 'LONGTEXT NULL');
    addColumnSafe($pdo, 'confrontantes', 'tipo_relacao', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'confrontantes', 'origem', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'confrontantes', 'lote', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'confrontantes', 'nome', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'confrontantes', 'cpf_cnpj', 'VARCHAR(32) NULL');
    addColumnSafe($pdo, 'confrontantes', 'rg', 'VARCHAR(32) NULL');
    addColumnSafe($pdo, 'confrontantes', 'nacionalidade', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'confrontantes', 'profissao', 'VARCHAR(150) NULL');
    addColumnSafe($pdo, 'confrontantes', 'estado_civil', 'VARCHAR(50) NULL');
    addColumnSafe($pdo, 'confrontantes', 'regime_bens', 'VARCHAR(100) NULL');
    addColumnSafe($pdo, 'confrontantes', 'endereco_completo', 'TEXT NULL');
    addColumnSafe($pdo, 'confrontantes', 'nome_conjuge', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'confrontantes', 'cpf_conjuge', 'VARCHAR(32) NULL');
    addColumnSafe($pdo, 'confrontantes', 'rg_conjuge', 'VARCHAR(32) NULL');
    addColumnSafe($pdo, 'confrontantes', 'genero', 'VARCHAR(10) NULL');

    addColumnSafe($pdo, 'levantamentos', 'compartilhamento_expira_em', 'VARCHAR(40) NULL');
    addColumnSafe($pdo, 'levantamentos', 'compartilhamento_pin_hash', 'VARCHAR(128) NULL');

    addColumnSafe($pdo, 'segmentos', 'desenho_id', 'INT NULL');
    addColumnSafe($pdo, 'banco_pontos', 'desenho_id', 'INT NULL');

    addColumnSafe($pdo, 'users', 'api_token', 'VARCHAR(255) NULL');
    addColumnSafe($pdo, 'users', 'token_created_at', 'DATETIME NULL');

    // Limpeza de campos UNIQUE com string vazia para NULL (evita erro 1062 no MySQL)
    try {
        $pdo->exec("UPDATE pessoas SET cpf_cnpj = NULL WHERE cpf_cnpj = '' OR TRIM(cpf_cnpj) = ''");
    } catch (Exception $e) {}
    try {
        $pdo->exec("UPDATE levantamentos SET codigo_compartilhamento = NULL WHERE codigo_compartilhamento = '' OR TRIM(codigo_compartilhamento) = ''");
    } catch (Exception $e) {}

    ensureSyncSchema($pdo);

    $checked = true;
}

/**
 * Tabelas do MySQL que participam da sincronização com os PCs (no SQLite, propriedade_proprietarios = propriedade_clientes).
 */
const SYNC_TABELAS_MYSQL = [
    'pessoas', 'profissionais', 'clientes', 'propriedades', 'propriedade_proprietarios',
    'desenhos', 'matriculas', 'levantamentos', 'pontos', 'segmentos', 'pendencias', 'confrontantes',
    'banco_pontos', 'anuencias_confrontantes', 'confrontante_coproprietarios', 'confrontante_envolvidos_usufruto',
    'cliente_documentos', 'alteracoes_sigef', 'arquivos_enviados_ia'
];

/**
 * Prepara o MySQL para o merge por registro (updated_at) e para as tabelas extras da sincronização.
 * Idempotente e executada uma única vez (flag 'schema_sync_v7' em configuracoes).
 * Triggers: carimbam updated_at (UTC, ms) em edições feitas direto na nuvem; o /sync/batch define @gg_sync
 * para que os triggers não sobrescrevam o carimbo vindo do PC.
 */
function ensureSyncSchema(PDO $pdo): string {
    try {
        $st = $pdo->prepare("SELECT valor FROM configuracoes WHERE chave = 'schema_sync_v7' LIMIT 1");
        $st->execute();
        $flag = $st->fetchColumn();
        if ($flag) return (string)$flag;
    } catch (Exception $e) {
        return 'indisponivel';
    }

    $ddl = [
        "CREATE TABLE IF NOT EXISTS desenhos (
            id INT AUTO_INCREMENT PRIMARY KEY,
            propriedade_id INT NOT NULL,
            nome VARCHAR(255) NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_desenhos_prop (propriedade_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "CREATE TABLE IF NOT EXISTS user_tokens (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            token_hash CHAR(64) NOT NULL,
            created_at DATETIME NOT NULL,
            UNIQUE KEY uq_user_tokens_hash (token_hash),
            INDEX idx_user_tokens_user (user_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "CREATE TABLE IF NOT EXISTS banco_pontos (
            id INT PRIMARY KEY,
            profissional_id INT NULL,
            levantamento_id INT NULL,
            matricula_id INT NULL,
            tipo_ponto VARCHAR(10) NULL,
            numero INT NULL,
            codigo_completo VARCHAR(100) NULL,
            norte DOUBLE NULL,
            este DOUBLE NULL,
            altitude DOUBLE NULL,
            lat DOUBLE NULL,
            lon DOUBLE NULL,
            sigma_n DOUBLE NULL,
            sigma_e DOUBLE NULL,
            sigma_z DOUBLE NULL,
            metodo_posicionamento VARCHAR(50) NULL,
            tipo_limite VARCHAR(50) NULL,
            cns_confrontante VARCHAR(50) NULL,
            matricula_confrontante VARCHAR(100) NULL,
            confrontante_descritivo TEXT NULL,
            planilha_origem VARCHAR(255) NULL,
            created_at TIMESTAMP NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "CREATE TABLE IF NOT EXISTS anuencias_confrontantes (
            id INT PRIMARY KEY,
            levantamento_id INT NULL,
            confrontante_id INT NULL,
            status_anuencia VARCHAR(50) NULL,
            caminho_documento_assinado TEXT NULL,
            data_atualizacao TIMESTAMP NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;"
    ];
    foreach ($ddl as $sql) {
        try { $pdo->exec($sql); } catch (Exception $e) {}
    }

    // Colunas de paridade SQLite <-> MySQL para evitar perda silenciosa no /sync/batch (v6)
    $colunasParidade = [
        ['pontos', 'alt_original', 'DOUBLE NULL'],
        ['pontos', 'sigma_e', 'DOUBLE NULL'],
        ['pontos', 'sigma_n', 'DOUBLE NULL'],
        ['pontos', 'lat_corrigido', 'DOUBLE NULL'],
        ['pontos', 'lon_corrigido', 'DOUBLE NULL'],
        ['pontos', 'alt_corrigido', 'DOUBLE NULL'],
        ['confrontantes', 'representante_json', 'MEDIUMTEXT NULL'],
        ['confrontantes', 'titular_assina', 'TINYINT(1) DEFAULT 1'],
        ['confrontantes', 'conjuge_assina', 'TINYINT(1) DEFAULT 1'],
        ['confrontante_coproprietarios', 'assina', 'TINYINT(1) DEFAULT 1'],
        ['confrontante_coproprietarios', 'conjuge_assina', 'TINYINT(1) DEFAULT 1'],
        ['cliente_documentos', 'pessoa_id', 'INT NULL'],
        ['cliente_documentos', 'uf_emissor', 'VARCHAR(10) NULL'],
        ['cliente_documentos', 'categoria_cnh', 'VARCHAR(20) NULL'],
        ['cliente_documentos', 'observacoes', 'TEXT NULL'],
        ['matriculas', 'valor_itr', 'DOUBLE NULL'],
        ['matriculas', 'matricula_origem_desenho_id', 'INT NULL'],
        ['matriculas', 'desenho_id', 'INT NULL'],
        ['desenhos', 'codigo_sigef', 'VARCHAR(100) NULL'],
        ['desenhos', 'area_sigef_ha', 'DECIMAL(12,4) NULL'],
        ['desenhos', 'caminho_arquivo_memorial_sigef', 'VARCHAR(255) NULL'],
        ['desenhos', 'caminho_arquivo_mapa_sigef', 'VARCHAR(255) NULL'],
        ['pontos', 'desenho_id', 'INT NULL'],
        ['segmentos', 'desenho_id', 'INT NULL'],
        ['banco_pontos', 'desenho_id', 'INT NULL'],
    ];
    foreach ($colunasParidade as [$tabPar, $colPar, $defPar]) {
        addColumnSafe($pdo, $tabPar, $colPar, $defPar);
    }

    $resultado = 'ok';
    foreach (SYNC_TABELAS_MYSQL as $t) {
        addColumnSafe($pdo, $t, 'updated_at', 'DATETIME(3) NULL');
        foreach ([
            "trg_sync_{$t}_bi" => "CREATE TRIGGER `trg_sync_{$t}_bi` BEFORE INSERT ON `{$t}` FOR EACH ROW SET NEW.updated_at = IFNULL(NEW.updated_at, UTC_TIMESTAMP(3))",
            "trg_sync_{$t}_bu" => "CREATE TRIGGER `trg_sync_{$t}_bu` BEFORE UPDATE ON `{$t}` FOR EACH ROW SET NEW.updated_at = IF(@gg_sync IS NULL AND (NEW.updated_at <=> OLD.updated_at), UTC_TIMESTAMP(3), NEW.updated_at)",
        ] as $nome => $sqlTrg) {
            try {
                $q = $pdo->prepare("SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = DATABASE() AND TRIGGER_NAME = ?");
                $q->execute([$nome]);
                if ((int)$q->fetchColumn() === 0) {
                    $pdo->exec($sqlTrg);
                }
            } catch (Exception $e) {
                $resultado = 'sem_triggers';
            }
        }
    }

    try {
        $pdo->prepare("INSERT INTO configuracoes (chave, valor) VALUES ('schema_sync_v7', ?) ON DUPLICATE KEY UPDATE valor = VALUES(valor)")->execute([$resultado]);
    } catch (Exception $e) {}
    return $resultado;
}

/**
 * Registra uma lápide (exclusão) de forma idempotente. Os PCs chamam a tabela de vínculos
 * de propriedade_clientes; no MySQL ela é propriedade_proprietarios.
 */
function registrarLapide(PDO $pdo, string $tabela, int $id, ?string $quando = null): void {
    if ($tabela === 'propriedade_proprietarios') $tabela = 'propriedade_clientes';
    $quando = ($quando && strtotime($quando)) ? date('Y-m-d H:i:s', strtotime($quando)) : date('Y-m-d H:i:s');
    try {
        $pdo->prepare(
            "INSERT INTO registros_excluidos (tabela, registro_id, excluido_em)
             SELECT ?, ?, ? FROM DUAL
             WHERE NOT EXISTS (SELECT 1 FROM registros_excluidos WHERE tabela = ? AND registro_id = ?)"
        )->execute([$tabela, $id, $quando, $tabela, $id]);
    } catch (Exception $e) {}
}

/**
 * Exclui um registro (e seus dependentes) gerando lápides para que os PCs removam o mesmo dado.
 */
function excluirComLapide(PDO $pdo, string $tabela, int $id): void {
    static $filhos = [
        'propriedades'  => [['matriculas', 'propriedade_id'], ['desenhos', 'propriedade_id'], ['levantamentos', 'propriedade_id'], ['propriedade_proprietarios', 'propriedade_id']],
        'levantamentos' => [['pontos', 'levantamento_id'], ['segmentos', 'levantamento_id'], ['confrontantes', 'levantamento_id'], ['anuencias_confrontantes', 'levantamento_id']],
    ];
    foreach ($filhos[$tabela] ?? [] as [$tf, $col]) {
        try {
            $st = $pdo->prepare("SELECT id FROM `{$tf}` WHERE `{$col}` = ?");
            $st->execute([$id]);
            foreach ($st->fetchAll(PDO::FETCH_COLUMN) as $fid) {
                excluirComLapide($pdo, $tf, (int)$fid);
            }
        } catch (Exception $e) {}
    }
    $pdo->prepare("DELETE FROM `{$tabela}` WHERE id = ?")->execute([$id]);
    registrarLapide($pdo, $tabela, $id);
}

/**
 * Lápides para todas as linhas de $tabela com $coluna = $valor (antes de um DELETE em massa).
 */
function lapidarPorColuna(PDO $pdo, string $tabela, string $coluna, int $valor): void {
    try {
        $st = $pdo->prepare("SELECT id FROM `{$tabela}` WHERE `{$coluna}` = ?");
        $st->execute([$valor]);
        foreach ($st->fetchAll(PDO::FETCH_COLUMN) as $rid) {
            registrarLapide($pdo, $tabela, (int)$rid);
        }
    } catch (Exception $e) {}
}

const GOV_PREFIXO_ATUAL = 'ENC:G4G3:';   // AES-256-GCM; mesmo layout de services/seguranca/crypto_service.py
const GOV_PREFIXO_LEGADO = 'ENC:G4G2:';  // antigo: AES-CBC (nuvem) ou CTR+HMAC (PC); só leitura
const GOV_AAD = 'gerencigeo:senha_gov';

/**
 * Chave atual. Para PC e nuvem lerem as senhas um do outro, GERENCIGEO_SECRET_KEY precisa ser a mesma nos dois.
 * Sem ela, usa a chave antiga da nuvem (comportamento anterior).
 */
function govChave(): string {
    return hash('sha256', ggCfg('GERENCIGEO_SECRET_KEY', APP_SECRET_KEY), true);
}

/** Chave do formato antigo da nuvem (AES-CBC), sempre derivada da constante. */
function govChaveLegada(): string {
    return hash('sha256', APP_SECRET_KEY, true);
}

function govEstaCifrada(string $valor): bool {
    return str_starts_with($valor, GOV_PREFIXO_ATUAL) || str_starts_with($valor, GOV_PREFIXO_LEGADO);
}

/**
 * Cifra uma senha GOV com AES-256-GCM: ENC:G4G3: + urlsafe_b64(iv[12] || ciphertext || tag[16]).
 * Valor já cifrado (qualquer formato) volta como está.
 */
function encryptGovPassword(string $plain): string {
    if (govEstaCifrada($plain)) {
        return $plain;
    }
    $iv = random_bytes(12);
    $tag = '';
    $ct = openssl_encrypt($plain, 'aes-256-gcm', govChave(), OPENSSL_RAW_DATA, $iv, $tag, GOV_AAD, 16);
    if ($ct === false || strlen($tag) !== 16) {
        throw new RuntimeException('Falha ao cifrar a senha GOV.');
    }
    return GOV_PREFIXO_ATUAL . strtr(base64_encode($iv . $ct . $tag), '+/', '-_');
}

/**
 * Lê o formato antigo do PC (CTR sobre HMAC-SHA256 + MAC), autenticado: devolve null se o MAC não confere.
 */
function govDecifrarLegadoPc(string $enc, string $chave): ?string {
    $raw = base64_decode(strtr(substr($enc, strlen(GOV_PREFIXO_LEGADO)), '-_', '+/'), true);
    if ($raw === false || strlen($raw) < 48) return null;
    $nonce = substr($raw, 0, 16);
    $mac = substr($raw, -32);
    $cifra = substr($raw, 16, -32);
    if (!hash_equals(hash_hmac('sha256', $nonce . $cifra, $chave, true), $mac)) return null;
    $fluxo = '';
    for ($i = 0; strlen($fluxo) < strlen($cifra); $i++) {
        $fluxo .= hash_hmac('sha256', $nonce . pack('N', $i), $chave, true);
    }
    return $cifra ^ substr($fluxo, 0, strlen($cifra));
}

/**
 * Decifra uma senha GOV (AES-GCM atual, legado do PC, legado AES-CBC da nuvem ou texto puro antigo).
 * Devolve '' quando não consegue decifrar (chave diferente, dado adulterado).
 */
function decryptGovPassword(string $enc): string {
    if (str_starts_with($enc, GOV_PREFIXO_ATUAL)) {
        $raw = base64_decode(strtr(substr($enc, strlen(GOV_PREFIXO_ATUAL)), '-_', '+/'), true);
        if ($raw === false || strlen($raw) < 28) return '';
        $iv = substr($raw, 0, 12);
        $tag = substr($raw, -16);
        $ct = substr($raw, 12, -16);
        $plain = openssl_decrypt($ct, 'aes-256-gcm', govChave(), OPENSSL_RAW_DATA, $iv, $tag, GOV_AAD);
        return $plain === false ? '' : $plain;
    }
    if (str_starts_with($enc, GOV_PREFIXO_LEGADO)) {
        // 1) formato do PC: o HMAC confirma sem ambiguidade
        foreach ([govChave(), govChaveLegada()] as $chave) {
            $plano = govDecifrarLegadoPc($enc, $chave);
            if ($plano !== null) return $plano;
        }
        // 2) formato antigo da nuvem (AES-CBC; o "ciphertext" é um texto base64)
        $raw = base64_decode(substr($enc, strlen(GOV_PREFIXO_LEGADO)), true);
        if ($raw === false || strlen($raw) <= 16) return '';
        $plain = openssl_decrypt(substr($raw, 16), 'aes-256-cbc', govChaveLegada(), 0, substr($raw, 0, 16));
        return $plain === false ? '' : $plain;
    }
    return $enc; // texto puro de bases muito antigas
}

/** Converte qualquer formato para o atual; se não der para decifrar, devolve o valor intacto (nada se perde). */
function govNormalizarParaAtual(string $valor): string {
    if (str_starts_with($valor, GOV_PREFIXO_ATUAL)) return $valor;
    $plano = decryptGovPassword($valor);
    if ($plano === '') return $valor;
    return encryptGovPassword($plano);
}

/**
 * CPF/CNPJ para gravação: só dígitos, exceto o CNPJ alfanumérico (14 caracteres [0-9A-Z] com letras).
 */
function limparDocumentoCliente($doc): ?string {
    if ($doc === null || trim((string)$doc) === '') return null;
    $bruto = strtoupper((string)preg_replace('/[^0-9A-Za-z]/', '', (string)$doc));
    if (strlen($bruto) === 14 && preg_match('/[A-Z]/', $bruto)) return $bruto;
    return (string)preg_replace('/\D/', '', (string)$doc);
}

/** Dígito verificador do CNPJ (numérico ou alfanumérico: valor do caractere = ord(c) - 48). */
function digitoCnpj(string $base): int {
    $pesos = strlen($base) === 12 ? [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] : [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2];
    $soma = 0;
    for ($i = 0; $i < strlen($base); $i++) {
        $soma += (ord($base[$i]) - 48) * $pesos[$i];
    }
    $resto = $soma % 11;
    return $resto < 2 ? 0 : 11 - $resto;
}

/** Valida CPF ou CNPJ (inclusive o alfanumérico). Vazio é válido (campo opcional). */
function validarCpfCnpj(?string $doc): bool {
    if ($doc === null || $doc === '') return true;
    $d = limparDocumentoCliente($doc) ?? '';
    if (strlen($d) === 11 && ctype_digit($d)) {
        if (preg_match('/^(\d)\1{10}$/', $d)) return false;
        for ($t = 9; $t < 11; $t++) {
            $soma = 0;
            for ($c = 0; $c < $t; $c++) {
                $soma += (int)$d[$c] * (($t + 1) - $c);
            }
            if ((($soma * 10) % 11) % 10 !== (int)$d[$t]) return false;
        }
        return true;
    }
    if (strlen($d) === 14 && preg_match('/^[0-9A-Z]{12}\d{2}$/', $d)) {
        if (preg_match('/^(.)\1{13}$/', $d)) return false;
        return digitoCnpj(substr($d, 0, 12)) === (int)$d[12] && digitoCnpj(substr($d, 0, 13)) === (int)$d[13];
    }
    return false;
}

/** Colunas de pessoas editáveis pelo cadastro: coluna => chaves aceitas no JSON (a primeira nomeia o histórico). */
function camposPessoaCliente(): array {
    $mesmoNome = [
        'nacionalidade', 'profissao', 'estado_civil', 'regime_bens', 'endereco_completo', 'nome_conjuge', 'cpf_conjuge',
        'rg_conjuge', 'genero_conjuge', 'nacionalidade_conjuge', 'profissao_conjuge', 'tipo_pessoa', 'razao_social',
        'nome_fantasia', 'inscricao_estadual', 'inscricao_municipal', 'representante_legal_id', 'cnh_numero',
        'cnh_categoria', 'cnh_validade', 'cnh_orgao_uf', 'rg_orgao', 'rg_uf', 'naturalidade',
        'certidao_casamento_matricula', 'rg_orgao_conjuge', 'rg_uf_conjuge', 'data_casamento', 'cartorio_casamento',
        'livro_casamento', 'folha_casamento', 'termo_casamento', 'bairro', 'endereco_sem_numero', 'numero_endereco',
    ];
    $campos = ['cpf_cnpj' => ['cpf_cnpj'], 'rg' => ['rg_ie', 'rg'], 'genero' => ['sexo', 'genero']];
    foreach ($mesmoNome as $coluna) {
        $campos[$coluna] = [$coluna];
    }
    return $campos;
}

/** Colunas de clientes editáveis pelo cadastro (mesma convenção de camposPessoaCliente). */
function camposClienteCliente(): array {
    return [
        'email' => ['email'], 'telefone' => ['telefone'], 'cidade' => ['cidade'], 'estado' => ['estado'],
        'cep' => ['cep'], 'data_nascimento_fundacao' => ['data_nascimento_fundacao'], 'sexo' => ['sexo', 'genero'],
    ];
}

/** Valor do JSON pronto para gravar: vazio vira NULL; documentos são normalizados. */
function normalizarCampoCliente(string $coluna, $valor) {
    if ($coluna === 'cpf_cnpj') return limparDocumentoCliente($valor);
    if ($coluna === 'cpf_conjuge') {
        $digitos = preg_replace('/\D/', '', (string)($valor ?? ''));
        return $digitos === '' ? null : $digitos;
    }
    if ($coluna === 'representante_legal_id') {
        return ($valor === null || $valor === '' || (int)$valor === 0) ? null : (int)$valor;
    }
    return emptyToNull($valor);
}

/** Texto comparável para o histórico (documentos só com os caracteres significativos). */
function textoParaHistorico(string $coluna, $valor): string {
    if ($valor === null) return '';
    if ($coluna === 'cpf_cnpj' || $coluna === 'cpf_conjuge') {
        return (string)limparDocumentoCliente($valor);
    }
    return (string)$valor;
}

function registrarHistoricoCliente(PDO $pdo, int $clienteId, string $campo, ?string $antigo, ?string $novo): void {
    $pdo->prepare("INSERT INTO cliente_historico_logs (id_cliente, campo_alterado, valor_antigo, valor_novo, data_alteracao) VALUES (?, ?, ?, ?, UTC_TIMESTAMP())")
        ->execute([$clienteId, $campo, $antigo, $novo]);
}

function registrarAcessoCliente(PDO $pdo, int $clienteId, string $tipo, string $acao, string $usuario): void {
    $pdo->prepare("INSERT INTO cliente_acesso_logs (id_cliente, tipo_dado, acao, usuario, ip_origem, data_acesso) VALUES (?, ?, ?, ?, ?, UTC_TIMESTAMP())")
        ->execute([$clienteId, $tipo, $acao, $usuario, $_SERVER['REMOTE_ADDR'] ?? 'desconhecido']);
}

/**
 * Exclui o cliente dentro da transação aberta pelo chamador. Retorna [erro|null, status].
 * A pessoa só é removida se não tiver outro papel (outro cliente ou confrontante). A exclusão fica em
 * cliente_exclusoes_log, que não é apagada junto com a trilha de acessos do cliente.
 */
function excluirClienteCompleto(PDO $pdo, int $cid, string $usuario): array {
    $st = $pdo->prepare("SELECT pessoa_id FROM clientes WHERE id = ?");
    $st->execute([$cid]);
    $pId = $st->fetchColumn();
    if ($pId === false) return ['Cliente não encontrado.', 404];

    $levantamentos = 0;
    $propriedades = 0;
    foreach (['propriedade_proprietarios', 'propriedade_clientes'] as $tabela) {
        try {
            $q = $pdo->prepare("SELECT COUNT(*) FROM {$tabela} pp JOIN levantamentos l ON pp.propriedade_id = l.propriedade_id WHERE pp.cliente_id = ?");
            $q->execute([$cid]);
            $levantamentos += (int)$q->fetchColumn();
            $q = $pdo->prepare("SELECT COUNT(*) FROM {$tabela} WHERE cliente_id = ?");
            $q->execute([$cid]);
            $propriedades = max($propriedades, (int)$q->fetchColumn());
        } catch (Exception $e) {}
    }
    if ($levantamentos > 0) return ['Não é possível excluir cliente com levantamentos vinculados.', 409];

    $nome = null;
    $docMascarado = null;
    if ($pId) {
        $q = $pdo->prepare("SELECT nome, cpf_cnpj FROM pessoas WHERE id = ?");
        $q->execute([$pId]);
        $ficha = $q->fetch();
        if ($ficha) {
            $nome = $ficha['nome'];
            $limpo = limparDocumentoCliente($ficha['cpf_cnpj']);
            $docMascarado = $limpo ? substr($limpo, 0, 3) . '***' . substr($limpo, -2) : null;
        }
    }
    $q = $pdo->prepare("SELECT COUNT(*) FROM cliente_acesso_logs WHERE id_cliente = ?");
    $q->execute([$cid]);
    $acessos = (int)$q->fetchColumn();
    $pdo->prepare("INSERT INTO cliente_exclusoes_log (cliente_id, nome, documento_mascarado, usuario, qtd_acessos_sensiveis, qtd_propriedades_desvinculadas, data_exclusao) VALUES (?, ?, ?, ?, ?, ?, UTC_TIMESTAMP())")
        ->execute([$cid, $nome, $docMascarado, $usuario, $acessos, $propriedades]);

    $pdo->prepare("DELETE FROM cliente_documentos WHERE cliente_id = ?")->execute([$cid]);
    $pdo->prepare("DELETE FROM cliente_acesso_logs WHERE id_cliente = ?")->execute([$cid]);
    $pdo->prepare("DELETE FROM cliente_historico_logs WHERE id_cliente = ?")->execute([$cid]);
    lapidarPorColuna($pdo, 'propriedade_proprietarios', 'cliente_id', $cid);
    $pdo->prepare("DELETE FROM propriedade_proprietarios WHERE cliente_id = ?")->execute([$cid]);
    $pdo->prepare("DELETE FROM propriedade_clientes WHERE cliente_id = ?")->execute([$cid]);
    $pdo->prepare("DELETE FROM clientes WHERE id = ?")->execute([$cid]);
    $pdo->prepare("INSERT INTO registros_excluidos (tabela, registro_id) VALUES ('clientes', ?)")->execute([$cid]);

    if ($pId) {
        $q = $pdo->prepare("SELECT COUNT(*) FROM clientes WHERE pessoa_id = ?");
        $q->execute([$pId]);
        $outroCliente = (int)$q->fetchColumn() > 0;
        $confrontante = false;
        try {
            $q = $pdo->prepare("SELECT COUNT(*) FROM confrontantes WHERE pessoa_id = ?");
            $q->execute([$pId]);
            $confrontante = (int)$q->fetchColumn() > 0;
        } catch (Exception $e) {}
        if (!$outroCliente && !$confrontante) {
            // representante_legal_id não tem FK: sem isso a PJ ficaria apontando para uma pessoa que não existe
            $pdo->prepare("UPDATE pessoas SET representante_legal_id = NULL WHERE representante_legal_id = ?")->execute([$pId]);
            $pdo->prepare("DELETE FROM pessoas WHERE id = ?")->execute([$pId]);
            $pdo->prepare("INSERT INTO registros_excluidos (tabela, registro_id) VALUES ('pessoas', ?)")->execute([$pId]);
        }
    }
    return [null, 200];
}

/**
 * Retorna JSON e finaliza a execução
 */
function jsonResponse(mixed $data, int $status = 200): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT);
    exit;
}

/**
 * Lê o corpo JSON da requisição
 */
function getJsonInput(): array {
    $raw = file_get_contents('php://input');
    if (empty($raw)) return [];
    $data = json_decode($raw, true);
    return is_array($data) ? $data : [];
}

/**
 * Converte string vazia ou apenas espaços em null
 */
function emptyToNull($val) {
    if ($val === null) return null;
    if (is_string($val)) {
        $t = trim($val);
        return $t === '' ? null : $t;
    }
    return $val;
}

/**
 * Ordenação natural crescente por numero_matricula (remove separadores de milhar como "19.798" -> 19798).
 */
function ordenarMatriculas(array $lista): array {
    $tokenizar = static function (string $bruto): array {
        $norm = preg_replace('/(?<=\d)\.(?=\d{3}(?:\D|$))/', '', $bruto);
        preg_match_all('/\d+|\D+/u', $norm ?? $bruto, $m);
        return $m[0] ?? [];
    };

    usort($lista, static function (array $a, array $b) use ($tokenizar): int {
        $strA = trim((string)($a['numero_matricula'] ?? ($a['numero'] ?? '')));
        $strB = trim((string)($b['numero_matricula'] ?? ($b['numero'] ?? '')));
        if ($strA === '' && $strB !== '') return 1;
        if ($strA !== '' && $strB === '') return -1;

        $toksA = $tokenizar($strA);
        $toksB = $tokenizar($strB);
        $len = min(count($toksA), count($toksB));
        for ($i = 0; $i < $len; $i++) {
            $ta = $toksA[$i];
            $tb = $toksB[$i];
            $numA = ctype_digit($ta);
            $numB = ctype_digit($tb);
            if ($numA && $numB) {
                $cmp = ((int)$ta) <=> ((int)$tb);
                if ($cmp !== 0) return $cmp;
            } elseif ($numA !== $numB) {
                return $numA ? -1 : 1;
            } else {
                $cmp = strcmp(mb_strtolower($ta, 'UTF-8'), mb_strtolower($tb, 'UTF-8'));
                if ($cmp !== 0) return $cmp;
            }
        }
        $cmpLen = count($toksA) <=> count($toksB);
        if ($cmpLen !== 0) return $cmpLen;
        $cmpRaw = strcmp(mb_strtolower($strA, 'UTF-8'), mb_strtolower($strB, 'UTF-8'));
        if ($cmpRaw !== 0) return $cmpRaw;
        return ((int)($a['id'] ?? 0)) <=> ((int)($b['id'] ?? 0));
    });
    return $lista;
}

/**
 * Obtém o usuário atualmente autenticado a partir do token
 */
function lerTokenRequisicao(): ?string {
    $token = null;
    $authHeader = $_SERVER['HTTP_AUTHORIZATION'] ?? '';
    if (!$authHeader && function_exists('getallheaders')) {
        $h = getallheaders();
        $authHeader = $h['Authorization'] ?? ($h['authorization'] ?? '');
    }
    if ($authHeader && preg_match('/Bearer\s+(\S+)/i', $authHeader, $m)) {
        $token = $m[1];
    } elseif (!empty($_SERVER['HTTP_X_AUTH_TOKEN'])) {
        $token = trim($_SERVER['HTTP_X_AUTH_TOKEN']);
    } elseif (!empty($_GET['token'])) {
        $token = trim($_GET['token']);
    }

    return $token ?: null;
}

/**
 * Emite um token por dispositivo (armazenado como hash SHA-256). Logar em um computador não derruba
 * a sessão dos outros. Mantém no máximo 20 tokens por usuário e descarta os com mais de 180 dias.
 */
function emitirToken(PDO $pdo, int $userId): string {
    $token = bin2hex(random_bytes(32));
    try {
        $pdo->prepare("INSERT INTO user_tokens (user_id, token_hash, created_at) VALUES (?, ?, NOW())")
            ->execute([$userId, hash('sha256', $token)]);
        $pdo->prepare("DELETE FROM user_tokens WHERE user_id = ? AND created_at < (NOW() - INTERVAL 180 DAY)")->execute([$userId]);
        $pdo->prepare(
            "DELETE FROM user_tokens WHERE user_id = ? AND id NOT IN (
                SELECT id FROM (SELECT id FROM user_tokens WHERE user_id = ? ORDER BY id DESC LIMIT 20) t
            )"
        )->execute([$userId, $userId]);
    } catch (Exception $e) {
        // Fallback legado (um token por usuário) se a tabela de tokens não estiver disponível
        try {
            $pdo->prepare("UPDATE users SET api_token = ?, token_created_at = NOW() WHERE id = ?")->execute([$token, $userId]);
        } catch (Exception $e2) {}
    }
    return $token;
}

function getAuthenticatedUser(PDO $pdo): ?array {
    $token = lerTokenRequisicao();
    if (!$token) {
        return null;
    }

    $cols = "u.id, u.name, u.email, u.role, u.is_blocked, u.profile_image, u.created_at";
    try {
        $stmt = $pdo->prepare("SELECT {$cols} FROM user_tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash = ? AND u.is_blocked = 0 LIMIT 1");
        $stmt->execute([hash('sha256', $token)]);
        $user = $stmt->fetch();
        if ($user) return $user;
    } catch (Exception $e) {}

    // Sessões antigas (token único em users.api_token) continuam válidas até o próximo login
    $stmt = $pdo->prepare("SELECT id, name, email, role, is_blocked, profile_image, created_at FROM users WHERE api_token = ? AND is_blocked = 0 LIMIT 1");
    $stmt->execute([$token]);
    $user = $stmt->fetch();
    return $user ?: null;
}

/**
 * Garante que a requisição está autenticada, retornando os dados do usuário ou encerrando com 401
 */
function requireAuth(PDO $pdo): array {
    $user = getAuthenticatedUser($pdo);
    if (!$user) {
        jsonResponse(['error' => 'Acesso negado: faça login ou forneça um token de autenticação válido.'], 401);
    }
    return $user;
}

function requireAdmin(PDO $pdo): array {
    $user = requireAuth($pdo);
    if (strtolower((string)($user['role'] ?? '')) !== 'admin') {
        jsonResponse(['error' => 'Acesso negado: operação restrita a administradores.'], 403);
    }
    return $user;
}

function revogarTokensUsuario(PDO $pdo, int $userId): void {
    try {
        $pdo->prepare("DELETE FROM user_tokens WHERE user_id = ?")->execute([$userId]);
        $pdo->prepare("UPDATE users SET api_token = NULL WHERE id = ?")->execute([$userId]);
    } catch (Exception $e) {}
}

/**
 * Atualiza o timestamp global de mutações para que outros computadores detectem alterações em tempo real
 */
function touchCloudSyncTimestamp(PDO $pdo): int {
    $ts = time();
    try {
        $stmt = $pdo->prepare("INSERT INTO configuracoes (chave, valor) VALUES ('cloud_last_sync_ts', ?) ON DUPLICATE KEY UPDATE valor = VALUES(valor)");
        $stmt->execute([(string)$ts]);
    } catch (Exception $e) {}
    return $ts;
}


// 3. Determinação da Rota e Método HTTP
$method = $_SERVER['REQUEST_METHOD'];
$requestUri = $_SERVER['REQUEST_URI'];
$route = isset($_GET['__route']) ? $_GET['__route'] : parse_url($requestUri, PHP_URL_PATH);

// Normalização da rota (remove prefixos e slashes residuais)
$route = preg_replace('#^.*/api\.php#', '', $route);
$route = '/' . trim($route, '/');

// --- A. Endpoints Públicos / Legados de Hub Cloud ---

// 1. Healthcheck / Status
if ((($route === '/' || $route === '') && empty($_GET['action']) && !isset($_GET['codigo'])) || $route === '/status' || (isset($_GET['action']) && $_GET['action'] === 'status')) {
    jsonResponse([
        'status' => 'online',
        'service' => 'GerenciGeo Cloud Hub (MySQL)',
        'version' => '2.0.0',
        'database' => 'MySQL Conectado',
        // diagnóstico sem segredos: indica se o gerencigeo_config.php (fora da pasta pública) foi encontrado
        'config_externa' => !empty($GLOBALS['gg_cfg']),
        'chave_compartilhada_definida' => ggCfg('GERENCIGEO_SECRET_KEY', '') !== '',
        'sync_schema' => (function () {
            try { return ensureSyncSchema(getDb()); } catch (Throwable $e) { return 'erro'; }
        })(),
        'timestamp' => time()
    ]);
}

// 1.1 Autenticação e Controle de Sessão
if ($route === '/auth/register' || (isset($_GET['action']) && $_GET['action'] === 'register')) {
    if ($method !== 'POST') {
        jsonResponse(['error' => 'Método não permitido.'], 405);
    }
    $input = getJsonInput();
    $name = trim((string)($input['name'] ?? ''));
    $email = trim(strtolower((string)($input['email'] ?? '')));
    $password = (string)($input['password'] ?? '');

    if (empty($name) || empty($email) || empty($password)) {
        jsonResponse(['error' => 'Informe seu nome completo, e-mail e senha.'], 400);
    }

    if (strlen($password) < 6) {
        jsonResponse(['error' => 'A senha deve conter no mínimo 6 caracteres.'], 400);
    }

    $pdo = getDb();
    $stmt = $pdo->prepare("SELECT id FROM users WHERE LOWER(email) = ? LIMIT 1");
    $stmt->execute([$email]);
    if ($stmt->fetch()) {
        jsonResponse(['error' => 'Este e-mail já está cadastrado no sistema.'], 400);
    }

    $totalUsers = (int)$pdo->query("SELECT COUNT(*) FROM users")->fetchColumn();
    $isFirstUser = ($totalUsers === 0);
    $assignedRole = $isFirstUser ? 'admin' : 'user';
    $assignedBlocked = $isFirstUser ? 0 : 1;

    $hashedPassword = password_hash($password, PASSWORD_BCRYPT);
    $stmt = $pdo->prepare("INSERT INTO users (name, email, password, role, is_blocked) VALUES (?, ?, ?, ?, ?)");
    $stmt->execute([$name, $email, $hashedPassword, $assignedRole, $assignedBlocked]);
    $userId = (int)$pdo->lastInsertId();

    $safeUser = [
        'id' => $userId,
        'name' => $name,
        'email' => $email,
        'role' => $assignedRole,
        'is_blocked' => $assignedBlocked,
        'profile_image' => null,
        'created_at' => date('Y-m-d H:i:s')
    ];

    if ($isFirstUser) {
        $token = emitirToken($pdo, $userId);
        jsonResponse([
            'status' => 'success',
            'pending_approval' => false,
            'token' => $token,
            'user' => $safeUser,
            'message' => 'Conta administradora criada com sucesso!'
        ]);
    }

    jsonResponse([
        'status' => 'success',
        'pending_approval' => true,
        'token' => null,
        'user' => $safeUser,
        'message' => 'Cadastro realizado! Sua conta está bloqueada aguardando aprovação de um administrador.'
    ]);
}

if ($route === '/auth/login' || $route === '/nuvem/login' || (isset($_GET['action']) && in_array($_GET['action'], ['login', 'nuvem_login'], true))) {
    if ($method !== 'POST') {
        jsonResponse(['error' => 'Método não permitido.'], 405);
    }
    $input = getJsonInput();
    $email = trim(strtolower((string)($input['email'] ?? '')));
    $password = (string)($input['password'] ?? '');

    if (empty($email) || empty($password)) {
        jsonResponse(['error' => 'Informe seu e-mail e sua senha.', 'mensagem' => 'Informe seu e-mail e sua senha.'], 400);
    }

    $pdo = getDb();
    $stmt = $pdo->prepare("SELECT id, name, email, password, role, is_blocked, profile_image, created_at FROM users WHERE LOWER(email) = ? LIMIT 1");
    $stmt->execute([$email]);
    $user = $stmt->fetch();

    // Mitigação de timing attack
    $dummyHash = '$2y$10$e8wF4nQ1l2D3k4j5h6g7f8e9d0c1b2a3s4d5f6g7h8j9k0l1z2x3c';
    if (!$user) {
        password_verify($password, $dummyHash);
        jsonResponse(['sucesso' => false, 'error' => 'E-mail ou senha incorretos.', 'mensagem' => 'E-mail ou senha incorretos.'], 401);
    }

    if (!empty($user['is_blocked'])) {
        jsonResponse(['sucesso' => false, 'error' => 'Os administradores bloquearam o seu acesso ou sua conta aguarda aprovação.', 'mensagem' => 'Os administradores bloquearam o seu acesso ou sua conta aguarda aprovação.'], 403);
    }

    if (!password_verify($password, $user['password'])) {
        jsonResponse(['sucesso' => false, 'error' => 'E-mail ou senha incorretos.', 'mensagem' => 'E-mail ou senha incorretos.'], 401);
    }

    $token = emitirToken($pdo, (int)$user['id']);

    jsonResponse([
        'sucesso' => true,
        'status' => 'success',
        'token' => $token,
        'user' => [
            'id' => (int)$user['id'],
            'name' => $user['name'],
            'email' => $user['email'],
            'role' => $user['role'] ?? 'admin',
            'profile_image' => $user['profile_image'] ?? null,
            'created_at' => $user['created_at'] ?? null
        ],
        'message' => 'Login realizado com sucesso.'
    ]);
}

if ($route === '/nuvem/realtime/status' || $route === '/nuvem/status' || (isset($_GET['action']) && in_array($_GET['action'], ['nuvem_status', 'realtime_status'], true))) {
    $pdo = getDb();
    $user = getAuthenticatedUser($pdo);
    jsonResponse([
        'status' => $user ? 'SYNCED' : 'UNAUTHENTICATED',
        'enabled' => true,
        'running' => true,
        'autenticado' => $user !== null,
        'user' => $user ? [
            'name' => $user['name'],
            'email' => $user['email'],
            'role' => $user['role'] ?? 'admin'
        ] : null,
        'last_sync' => date('d/m/Y H:i'),
        'last_check' => date('d/m/Y H:i'),
        'pending_push' => false,
        'pending_tables' => [],
        'check_interval' => 60,
        'server_time' => date('Y-m-d H:i:s')
    ]);
}

if ($route === '/auth/logout' || $route === '/nuvem/logout' || (isset($_GET['action']) && in_array($_GET['action'], ['logout', 'nuvem_logout'], true))) {
    $pdo = getDb();
    $user = getAuthenticatedUser($pdo);
    if ($user) {
        $tk = lerTokenRequisicao();
        try {
            // Encerra apenas a sessão deste computador; os demais continuam conectados
            $pdo->prepare("DELETE FROM user_tokens WHERE token_hash = ?")->execute([hash('sha256', (string)$tk)]);
            $pdo->prepare("UPDATE users SET api_token = NULL WHERE id = ? AND api_token = ?")->execute([$user['id'], $tk]);
        } catch (Exception $e) {}
    }
    jsonResponse(['sucesso' => true, 'status' => 'success', 'message' => 'Logout realizado com sucesso.']);
}

if ($route === '/auth/me' || (isset($_GET['action']) && $_GET['action'] === 'me')) {
    $pdo = getDb();
    $user = requireAuth($pdo);
    jsonResponse([
        'status' => 'success',
        'user' => [
            'id' => (int)$user['id'],
            'name' => $user['name'],
            'email' => $user['email'],
            'role' => $user['role'] ?? 'admin',
            'is_blocked' => (int)($user['is_blocked'] ?? 0),
            'profile_image' => $user['profile_image'] ?? null,
            'created_at' => $user['created_at'] ?? null
        ]
    ]);
}

if ($route === '/auth/change-password' && $method === 'POST') {
    $pdo = getDb();
    $authUser = requireAuth($pdo);
    $input = getJsonInput();
    $currentPwd = (string)($input['current_password'] ?? '');
    $newPwd = (string)($input['new_password'] ?? '');

    if ($currentPwd === '' || $newPwd === '') {
        jsonResponse(['error' => 'Informe a senha atual e a nova senha.'], 400);
    }
    if (strlen($newPwd) < 6) {
        jsonResponse(['error' => 'A nova senha deve conter no mínimo 6 caracteres.'], 400);
    }

    $stmt = $pdo->prepare("SELECT password FROM users WHERE id = ? LIMIT 1");
    $stmt->execute([(int)$authUser['id']]);
    $row = $stmt->fetch();
    if (!$row || !password_verify($currentPwd, $row['password'])) {
        jsonResponse(['error' => 'Senha atual incorreta.'], 401);
    }

    $newHash = password_hash($newPwd, PASSWORD_BCRYPT);
    $pdo->prepare("UPDATE users SET password = ? WHERE id = ?")->execute([$newHash, (int)$authUser['id']]);
    jsonResponse(['status' => 'success', 'message' => 'Senha alterada com sucesso.']);
}

if ($route === '/auth/users') {
    $pdo = getDb();
    $admin = requireAdmin($pdo);

    if ($method === 'GET') {
        $stmt = $pdo->query("
            SELECT u.id, u.name, u.email, u.role, u.is_blocked, u.profile_image, u.created_at,
                   (SELECT COUNT(*) FROM user_tokens t WHERE t.user_id = u.id) AS active_sessions_count
            FROM users u
            ORDER BY u.is_blocked DESC, CASE u.role WHEN 'admin' THEN 1 WHEN 'moderator' THEN 2 ELSE 3 END ASC, u.id ASC
        ");
        $users = [];
        while ($r = $stmt->fetch()) {
            $users[] = [
                'id' => (int)$r['id'],
                'name' => $r['name'],
                'email' => $r['email'],
                'role' => $r['role'] ?? 'user',
                'is_blocked' => (int)($r['is_blocked'] ?? 0),
                'profile_image' => $r['profile_image'] ?? null,
                'created_at' => $r['created_at'] ?? null,
                'active_sessions_count' => (int)($r['active_sessions_count'] ?? 0)
            ];
        }
        jsonResponse(['status' => 'success', 'users' => $users]);
    }

    if ($method === 'POST') {
        $input = getJsonInput();
        $name = trim((string)($input['name'] ?? ''));
        $email = trim(strtolower((string)($input['email'] ?? '')));
        $password = (string)($input['password'] ?? '');
        $role = trim(strtolower((string)($input['role'] ?? 'user')));
        $isBlocked = !empty($input['is_blocked']) ? 1 : 0;

        if ($name === '' || $email === '' || $password === '') {
            jsonResponse(['error' => 'Informe nome, e-mail e senha.'], 400);
        }
        if (strlen($password) < 6) {
            jsonResponse(['error' => 'A senha deve conter no mínimo 6 caracteres.'], 400);
        }
        if (!in_array($role, ['admin', 'moderator', 'user'], true)) {
            jsonResponse(['error' => 'Perfil inválido. Use admin, moderator ou user.'], 400);
        }

        $chk = $pdo->prepare("SELECT id FROM users WHERE LOWER(email) = ? LIMIT 1");
        $chk->execute([$email]);
        if ($chk->fetch()) {
            jsonResponse(['error' => 'Este e-mail já está cadastrado no sistema.'], 400);
        }

        $hash = password_hash($password, PASSWORD_BCRYPT);
        $pdo->prepare("INSERT INTO users (name, email, password, role, is_blocked) VALUES (?, ?, ?, ?, ?)")
            ->execute([$name, $email, $hash, $role, $isBlocked]);
        $newId = (int)$pdo->lastInsertId();

        jsonResponse([
            'status' => 'success',
            'user' => [
                'id' => $newId,
                'name' => $name,
                'email' => $email,
                'role' => $role,
                'is_blocked' => $isBlocked,
                'profile_image' => null,
                'created_at' => date('Y-m-d H:i:s'),
                'active_sessions_count' => 0
            ],
            'message' => 'Usuário criado com sucesso.'
        ]);
    }
    jsonResponse(['error' => 'Método não permitido.'], 405);
}

if (preg_match('#^/auth/users/(\d+)/reset-password$#', $route, $m) && $method === 'POST') {
    $pdo = getDb();
    requireAdmin($pdo);
    $targetId = (int)$m[1];
    $input = getJsonInput();
    $newPwd = (string)($input['new_password'] ?? '');

    if (strlen($newPwd) < 6) {
        jsonResponse(['error' => 'A nova senha deve conter no mínimo 6 caracteres.'], 400);
    }

    $chk = $pdo->prepare("SELECT id FROM users WHERE id = ? LIMIT 1");
    $chk->execute([$targetId]);
    if (!$chk->fetch()) {
        jsonResponse(['error' => 'Usuário não encontrado.'], 404);
    }

    $hash = password_hash($newPwd, PASSWORD_BCRYPT);
    $pdo->prepare("UPDATE users SET password = ? WHERE id = ?")->execute([$hash, $targetId]);
    revogarTokensUsuario($pdo, $targetId);
    jsonResponse(['status' => 'success', 'message' => 'Senha redefinida e sessões anteriores encerradas.']);
}

if (preg_match('#^/auth/users/(\d+)/revoke-sessions$#', $route, $m) && $method === 'POST') {
    $pdo = getDb();
    requireAdmin($pdo);
    $targetId = (int)$m[1];

    $chk = $pdo->prepare("SELECT id FROM users WHERE id = ? LIMIT 1");
    $chk->execute([$targetId]);
    if (!$chk->fetch()) {
        jsonResponse(['error' => 'Usuário não encontrado.'], 404);
    }

    revogarTokensUsuario($pdo, $targetId);
    jsonResponse(['status' => 'success', 'message' => 'Todas as sessões deste usuário foram encerradas.']);
}

if (preg_match('#^/auth/users/(\d+)$#', $route, $m)) {
    $pdo = getDb();
    $admin = requireAdmin($pdo);
    $targetId = (int)$m[1];

    $chk = $pdo->prepare("SELECT id, name, email, role, is_blocked, profile_image, created_at FROM users WHERE id = ? LIMIT 1");
    $chk->execute([$targetId]);
    $target = $chk->fetch();
    if (!$target) {
        jsonResponse(['error' => 'Usuário não encontrado.'], 404);
    }

    if ($method === 'PUT') {
        $input = getJsonInput();
        $newName = isset($input['name']) ? trim((string)$input['name']) : $target['name'];
        $newEmail = isset($input['email']) ? trim(strtolower((string)$input['email'])) : $target['email'];
        $newRole = isset($input['role']) ? trim(strtolower((string)$input['role'])) : ($target['role'] ?? 'user');
        $newBlocked = isset($input['is_blocked']) ? (!empty($input['is_blocked']) ? 1 : 0) : (int)$target['is_blocked'];

        if ($newName === '' || $newEmail === '') {
            jsonResponse(['error' => 'Nome e e-mail são obrigatórios.'], 400);
        }
        if (!in_array($newRole, ['admin', 'moderator', 'user'], true)) {
            jsonResponse(['error' => 'Perfil inválido. Use admin, moderator ou user.'], 400);
        }
        if ($targetId === (int)$admin['id']) {
            if ($newBlocked === 1) {
                jsonResponse(['error' => 'Você não pode bloquear sua própria conta.'], 400);
            }
            if ($newRole !== 'admin') {
                jsonResponse(['error' => 'Você não pode remover seu próprio perfil de administrador.'], 400);
            }
        }

        $dup = $pdo->prepare("SELECT id FROM users WHERE LOWER(email) = ? AND id != ? LIMIT 1");
        $dup->execute([$newEmail, $targetId]);
        if ($dup->fetch()) {
            jsonResponse(['error' => 'Já existe outro usuário com este e-mail.'], 400);
        }

        $pdo->prepare("UPDATE users SET name = ?, email = ?, role = ?, is_blocked = ? WHERE id = ?")
            ->execute([$newName, $newEmail, $newRole, $newBlocked, $targetId]);

        if ($newBlocked === 1) {
            revogarTokensUsuario($pdo, $targetId);
        }

        $stCnt = $pdo->prepare("SELECT COUNT(*) FROM user_tokens WHERE user_id = ?");
        $stCnt->execute([$targetId]);
        $sessCnt = (int)$stCnt->fetchColumn();

        jsonResponse([
            'status' => 'success',
            'user' => [
                'id' => $targetId,
                'name' => $newName,
                'email' => $newEmail,
                'role' => $newRole,
                'is_blocked' => $newBlocked,
                'profile_image' => $target['profile_image'] ?? null,
                'created_at' => $target['created_at'] ?? null,
                'active_sessions_count' => $sessCnt
            ],
            'message' => 'Dados do usuário atualizados com sucesso.'
        ]);
    }

    if ($method === 'DELETE') {
        if ($targetId === (int)$admin['id']) {
            jsonResponse(['error' => 'Você não pode excluir sua própria conta.'], 400);
        }
        revogarTokensUsuario($pdo, $targetId);
        $pdo->prepare("DELETE FROM users WHERE id = ?")->execute([$targetId]);
        jsonResponse(['status' => 'success', 'message' => 'Usuário excluído com sucesso.']);
    }

    jsonResponse(['error' => 'Método não permitido.'], 405);
}

// 2. Estatísticas do Dashboard
if ($route === '/stats' || (isset($_GET['action']) && $_GET['action'] === 'stats')) {
    $pdo = getDb();
    $totalClientes = (int)$pdo->query("SELECT COUNT(*) FROM clientes")->fetchColumn();
    $totalProps = (int)$pdo->query("SELECT COUNT(*) FROM propriedades")->fetchColumn();
    $totalProf = (int)$pdo->query("SELECT COUNT(*) FROM profissionais")->fetchColumn();
    $totalLevs = (int)$pdo->query("SELECT COUNT(*) FROM levantamentos")->fetchColumn();

    jsonResponse([
        'clientes' => $totalClientes,
        'propriedades' => $totalProps,
        'profissionais' => $totalProf,
        'levantamentos' => $totalLevs
    ]);
}

// 3. Alertas do Dashboard
if ($route === '/dashboard/alerts' || (isset($_GET['action']) && $_GET['action'] === 'alerts')) {
    $pdo = getDb();
    $stmt = $pdo->query("SELECT * FROM pendencias WHERE status = 'PENDENTE' ORDER BY CASE prioridade WHEN 'ALTA' THEN 1 WHEN 'MEDIA' THEN 2 ELSE 3 END ASC, prazo ASC, id DESC LIMIT 10");
    $alerts = [];
    while ($row = $stmt->fetch()) {
        $prioridade = $row['prioridade'] ?? 'MEDIA';
        $alerts[] = [
            'id' => $row['id'],
            'tipo' => 'MANUAL',
            'prioridade' => $prioridade,
            'titulo' => $row['titulo'],
            'mensagem' => $row['descricao'] ?? ($row['prazo'] ? "Prazo: " . $row['prazo'] : "Tarefa ({$prioridade})"),
            'prazo' => $row['prazo'] ?? null,
            'icone' => 'check-square',
            'acao' => [
                'tipo' => 'concluir',
                'id' => $row['id'],
                'rotulo' => 'Concluir'
            ]
        ];
    }
    jsonResponse(['alerts' => $alerts]);
}

// 4. Geometrias das Matrículas para o Mapa Geral
if ($route === '/dashboard/matriculas-geometrias' || (isset($_GET['action']) && $_GET['action'] === 'matriculas-geometrias')) {
    try {
        $pdo = getDb();
        // Busca matrículas com levantamentos ativos
        $sqlMats = "
            SELECT m.id, COALESCE(m.numero_matricula, m.numero) as numero_matricula, m.area_ha, m.propriedade_id,
                   COALESCE(p.nome_propriedade, p.nome) as nome_propriedade, p.municipio, p.uf,
                   l.id as levantamento_id
            FROM matriculas m
            JOIN propriedades p ON m.propriedade_id = p.id
            JOIN levantamentos l ON l.propriedade_id = p.id
            WHERE l.status != 'ARQUIVADO'
              AND l.id = (
                  SELECT id FROM levantamentos
                  WHERE propriedade_id = p.id AND status != 'ARQUIVADO'
                  ORDER BY id DESC LIMIT 1
              )
        ";
        $stmtMats = $pdo->query($sqlMats);
        $rowsMats = $stmtMats->fetchAll(PDO::FETCH_ASSOC);

        $result = [];
        if (!empty($rowsMats)) {
            $matriculaIds = array_map(fn($r) => (int)$r['id'], $rowsMats);
            $inPlaceholders = implode(',', array_fill(0, count($matriculaIds), '?'));

            $sqlPts = "
                SELECT levantamento_id, matricula_id, lat, lon, lat_corrigido, lon_corrigido, nome_vertice
                FROM pontos
                WHERE matricula_id IN ({$inPlaceholders})
                  AND (ignorar_poligono IS NULL OR ignorar_poligono = 0)
                ORDER BY CASE WHEN ordem_caminhamento IS NULL OR ordem_caminhamento = 0 THEN 999999 ELSE ordem_caminhamento END ASC, id ASC
            ";
            $stmtPts = $pdo->prepare($sqlPts);
            $stmtPts->execute($matriculaIds);
            $allPts = $stmtPts->fetchAll(PDO::FETCH_ASSOC);

            $ptsByMatLev = [];
            foreach ($allPts as $pt) {
                $lat = $pt['lat_corrigido'] ?? $pt['lat'];
                $lon = $pt['lon_corrigido'] ?? $pt['lon'];
                if ($lat !== null && $lon !== null && is_numeric($lat) && is_numeric($lon)) {
                    $key = $pt['levantamento_id'] . '_' . $pt['matricula_id'];
                    $ptsByMatLev[$key][] = [
                        'lat' => (float)$lat,
                        'lon' => (float)$lon,
                        'nome' => $pt['nome_vertice'] ?? ''
                    ];
                }
            }

            foreach ($rowsMats as $mat) {
                $key = $mat['levantamento_id'] . '_' . $mat['id'];
                $coords = $ptsByMatLev[$key] ?? [];
                if (count($coords) >= 3) {
                    $mat['coordenadas'] = $coords;
                    $result[] = $mat;
                }
            }
        }

        jsonResponse($result);
    } catch (Throwable $e) {
        error_log("Erro ao carregar geometrias para o mapa: " . $e->getMessage());
        jsonResponse([]);
    }
}

// 5. Proxy SIGEF / INCRA Seguro (espelho de routes/processamento.py::proxy_sigef)
// Só o Geoportal do INCRA (GeoServer) é consultado pelo app; o servidor antigo (i3Geo) foi desativado.
const SIGEF_PROXY_HOSTS = ['geoportal.incra.gov.br'];
const SIGEF_PROXY_MAX_BYTES = 2000000;
const SIGEF_PROXY_MAX_REDIRECTS = 3;
const SIGEF_PROXY_PRAZO_TOTAL_S = 11; // abaixo dos 12 s que o front espera antes de abortar

/** Valida https://<host permitido>[:443]/... sem credenciais. Devolve [url|null, mensagem|null, status]. */
function sigefProxyValidarUrl(string $url): array {
    $p = parse_url(trim($url));
    if ($p === false || !isset($p['scheme']) || !isset($p['host'])) {
        return [null, 'URL inválida.', 400];
    }
    if (strtolower($p['scheme']) !== 'https') {
        return [null, 'Somente URLs https são aceitas pelo proxy do SIGEF.', 400];
    }
    if (isset($p['user']) || isset($p['pass']) || (isset($p['port']) && (int)$p['port'] !== 443)) {
        return [null, 'URL inválida para o proxy do SIGEF.', 400];
    }
    if (!in_array(strtolower($p['host']), SIGEF_PROXY_HOSTS, true)) {
        return [null, 'Destino não permitido pelo proxy do SIGEF.', 403];
    }
    return [trim($url), null, 200];
}

/** Resolve um Location (absoluto ou relativo) contra a URL atual. */
function sigefProxyResolverLocation(string $atual, string $location): string {
    if (preg_match('#^https?://#i', $location)) {
        return $location;
    }
    $p = parse_url($atual);
    $base = ($p['scheme'] ?? 'https') . '://' . ($p['host'] ?? '');
    if (strpos($location, '/') === 0) {
        return $base . $location;
    }
    $dir = isset($p['path']) ? preg_replace('#/[^/]*$#', '/', $p['path']) : '/';
    return $base . $dir . $location;
}

if ($route === '/proxy/sigef' || (isset($_GET['action']) && $_GET['action'] === 'proxy_sigef')) {
    $targetUrl = isset($_GET['url']) ? trim((string)$_GET['url']) : '';
    if ($targetUrl === '') {
        jsonResponse(['error' => 'Parâmetro url é obrigatório.'], 400);
    }
    [$alvo, $erroUrl, $statusUrl] = sigefProxyValidarUrl($targetUrl);
    if ($alvo === null) {
        jsonResponse(['error' => $erroUrl], $statusUrl);
    }

    $prazo = microtime(true) + SIGEF_PROXY_PRAZO_TOTAL_S;
    $body = '';
    $httpCode = 0;
    $grande = false;
    $seguiu = false;
    for ($salto = 0; $salto <= SIGEF_PROXY_MAX_REDIRECTS; $salto++) {
        $restante = $prazo - microtime(true);
        if ($restante <= 0.5) {
            jsonResponse(['error' => 'Tempo limite de resposta do INCRA esgotado.'], 504);
        }
        $location = null;
        $body = '';
        $ch = curl_init();
        curl_setopt($ch, CURLOPT_URL, $alvo);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 4);
        curl_setopt($ch, CURLOPT_TIMEOUT, (int)max(1, ceil($restante)));
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, 2);
        curl_setopt($ch, CURLOPT_FOLLOWLOCATION, false);
        curl_setopt($ch, CURLOPT_USERAGENT, 'GerenciGeo Cloud Proxy/2.0');
        curl_setopt($ch, CURLOPT_HEADERFUNCTION, function ($c, $linha) use (&$location) {
            if (stripos($linha, 'location:') === 0) {
                $location = trim(substr($linha, 9));
            }
            return strlen($linha);
        });
        curl_setopt($ch, CURLOPT_WRITEFUNCTION, function ($c, $dados) use (&$body, &$grande) {
            if (strlen($body) + strlen($dados) > SIGEF_PROXY_MAX_BYTES) {
                $grande = true;
                return 0; // aborta a transferência
            }
            $body .= $dados;
            return strlen($dados);
        });
        $ok = curl_exec($ch);
        $httpCode = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $errno = curl_errno($ch);
        curl_close($ch);

        if ($grande) {
            jsonResponse(['error' => 'Resposta do INCRA grande demais.'], 502);
        }
        if ($ok === false) {
            if ($errno === CURLE_OPERATION_TIMEDOUT) {
                jsonResponse(['error' => 'Tempo limite de resposta do INCRA esgotado.'], 504);
            }
            jsonResponse(['error' => 'Falha de comunicação com o servidor do INCRA.'], 502);
        }
        if ($httpCode >= 300 && $httpCode < 400 && $location) {
            // Cada salto é revalidado: um redirecionamento não pode levar a um host fora da allowlist
            [$alvo, $erroUrl, $statusUrl] = sigefProxyValidarUrl(sigefProxyResolverLocation($alvo, $location));
            if ($alvo === null) {
                jsonResponse(['error' => $erroUrl], $statusUrl);
            }
            $seguiu = true;
            continue;
        }
        $seguiu = false;
        break;
    }
    if ($seguiu) {
        jsonResponse(['error' => 'O INCRA redirecionou a consulta além do limite permitido.'], 502);
    }
    if ($httpCode >= 400 || $httpCode < 200) {
        jsonResponse(['error' => 'O INCRA respondeu com HTTP ' . $httpCode . '.'], 502);
    }

    // O GeoServer do Geoportal responde em UTF-8; só converte se o conteúdo não for UTF-8 válido
    // (converter às cegas a partir de ISO-8859-1 estragava os acentos, pois ele aceita qualquer byte).
    $textoUtf8 = $body;
    if (function_exists('mb_check_encoding') && !mb_check_encoding($body, 'UTF-8') && function_exists('mb_convert_encoding')) {
        $textoUtf8 = mb_convert_encoding($body, 'UTF-8', 'ISO-8859-1');
    }

    $jsonDecoded = json_decode($textoUtf8, true);
    if (!is_array($jsonDecoded)) {
        jsonResponse(['error' => 'Resposta não é JSON', 'raw' => substr($textoUtf8, 0, 500)]);
    }
    // Garante que 'id' da feature seja o UUID de parcela_codigo do SIGEF (o id do GeoServer é 'sigef_geo.N')
    if (isset($jsonDecoded['features']) && is_array($jsonDecoded['features'])) {
        foreach ($jsonDecoded['features'] as &$feat) {
            if (isset($feat['properties']) && is_array($feat['properties'])) {
                $uuid = $feat['properties']['parcela_codigo'] ?? ($feat['properties']['co_parcela'] ?? ($feat['properties']['id_parcela'] ?? null));
                if ($uuid) {
                    $feat['id'] = trim((string)$uuid);
                }
            }
        }
        unset($feat);
    }
    jsonResponse($jsonDecoded);
}

// 6. Leitura e Gravação de Levantamento Compartilhado Público (por código)
if (isset($_GET['codigo']) && $method === 'GET') {
    $codigo = preg_replace('/[^a-zA-Z0-9]/', '', (string)$_GET['codigo']);
    if (!empty($codigo)) {
        try {
            require_once __DIR__ . '/api_publico.php';
            $pin = trim((string)($_SERVER['HTTP_X_SHARE_PIN'] ?? ''));
            $res = obterLevantamentoPublico(getDb(), $codigo, $pin);
            // Dados do cliente: nunca em cache de navegador/proxy nem em buscadores
            header('Cache-Control: no-store, max-age=0');
            header('X-Robots-Tag: noindex, nofollow');
            jsonResponse($res['body'], $res['status']);
        } catch (Throwable $e) {
            error_log('[levantamento-publico] ' . $e->getMessage());
            jsonResponse(['error' => 'Erro ao carregar o levantamento compartilhado.'], 500);
        }
    }
    jsonResponse(['error' => 'Levantamento não localizado ou código inválido.'], 404);
}

// --- B. Endpoints REST Administrativos (Clientes, Propriedades, Levantamentos) ---

$pdo = getDb();

// 1. ROTAS DE CLIENTES
if (preg_match('#^/clientes(?:/([0-9]+))?(?:/([a-zA-Z0-9_-]+))?$#', $route, $matches)) {
    $id = isset($matches[1]) && $matches[1] !== '' ? (int)$matches[1] : null;
    $subAction = isset($matches[2]) ? $matches[2] : null;

    // Cadastro de clientes (CPF/CNPJ, contatos, senha GOV): nada sem login
    $authUser = requireAuth($pdo);
    $usuarioAuditoria = (string)($authUser['name'] ?? ($authUser['email'] ?? 'Operador Web'));

    // POST /clientes/{id}/revelar-senha (Auditoria e revelação)
    if ($method === 'POST' && $id && $subAction === 'revelar-senha') {
        $stmt = $pdo->prepare("SELECT senha_gov FROM clientes WHERE id = ?");
        $stmt->execute([$id]);
        $row = $stmt->fetch();
        if (!$row) jsonResponse(['error' => 'Cliente não encontrado.'], 404);
        if (empty($row['senha_gov'])) jsonResponse(['senha_gov' => null, 'message' => 'Nenhuma senha cadastrada.']);

        $decrypted = decryptGovPassword((string)$row['senha_gov']);
        if ($decrypted === '') {
            jsonResponse(['error' => 'Não foi possível decifrar a senha GOV (chave de criptografia diferente da usada ao gravar).'], 409);
        }
        registrarAcessoCliente($pdo, $id, 'SENHA_GOV', 'REVELACAO_VISUAL', $usuarioAuditoria);
        jsonResponse(['senha_gov' => $decrypted]);
    }

    // GET /clientes/{id}/historico (alterações cadastrais)
    if ($method === 'GET' && $id && $subAction === 'historico') {
        $stmt = $pdo->prepare("SELECT campo_alterado, valor_antigo, valor_novo, data_alteracao FROM cliente_historico_logs WHERE id_cliente = ? ORDER BY data_alteracao DESC, id DESC");
        $stmt->execute([$id]);
        jsonResponse($stmt->fetchAll());
    }

    // GET /clientes/{id}/acessos (trilha de acessos a dados sensíveis)
    if ($method === 'GET' && $id && $subAction === 'acessos') {
        $stmt = $pdo->prepare("SELECT id, tipo_dado, acao, usuario, ip_origem, data_acesso FROM cliente_acesso_logs WHERE id_cliente = ? ORDER BY data_acesso DESC, id DESC");
        $stmt->execute([$id]);
        jsonResponse($stmt->fetchAll());
    }

    // GET /clientes/{id}/documentos
    if ($method === 'GET' && $id && $subAction === 'documentos') {
        $stmt = $pdo->prepare("SELECT * FROM cliente_documentos WHERE cliente_id = ? ORDER BY id DESC");
        $stmt->execute([$id]);
        jsonResponse($stmt->fetchAll());
    }

    // GET /clientes/{id} (Detalhes de um cliente)
    if ($method === 'GET' && $id && !$subAction) {
        $sql = "SELECT c.*, 
                       p.nome as nome_completo,
                       p.nome,
                       p.cpf_cnpj,
                       p.rg,
                       p.rg as rg_ie,
                       p.genero,
                       p.nacionalidade,
                       p.profissao, 
                       p.estado_civil,
                       p.regime_bens,
                       p.endereco_completo,
                       p.endereco_sem_numero,
                       p.numero_endereco,
                       p.bairro,
                       p.nome_conjuge, 
                       p.cpf_conjuge,
                       p.rg_conjuge,
                       p.genero_conjuge,
                       p.nacionalidade_conjuge,
                       p.profissao_conjuge,
                       p.rg_orgao_conjuge,
                       p.rg_uf_conjuge,
                       p.data_casamento,
                       p.cartorio_casamento,
                       p.livro_casamento,
                       p.folha_casamento,
                       p.termo_casamento,
                       p.tipo_pessoa,
                       p.razao_social,
                       p.nome_fantasia,
                       p.inscricao_estadual,
                       p.inscricao_municipal,
                       p.representante_legal_id,
                       rep.nome as representante_legal_nome,
                       p.cnh_numero,
                       p.cnh_categoria,
                       p.cnh_validade,
                       p.cnh_orgao_uf,
                       p.rg_orgao,
                       p.rg_uf,
                       p.naturalidade,
                       p.certidao_casamento_matricula,
                       (SELECT COUNT(*) FROM propriedades pr
                        WHERE pr.id IN (SELECT propriedade_id FROM propriedade_proprietarios WHERE cliente_id = c.id)
                           OR pr.id IN (SELECT propriedade_id FROM propriedade_clientes WHERE cliente_id = c.id)
                       ) as total_propriedades,
                       (SELECT COUNT(*) FROM cliente_documentos cd WHERE cd.cliente_id = c.id OR cd.pessoa_id = c.pessoa_id) as total_documentos,
                       (SELECT COUNT(DISTINCT l.id) FROM levantamentos l WHERE l.propriedade_id IN (
                            SELECT propriedade_id FROM propriedade_proprietarios WHERE cliente_id = c.id
                            UNION
                            SELECT propriedade_id FROM propriedade_clientes WHERE cliente_id = c.id
                        )) as total_levantamentos
                FROM clientes c
                JOIN pessoas p ON c.pessoa_id = p.id
                LEFT JOIN pessoas rep ON p.representante_legal_id = rep.id
                WHERE c.id = ?";
        $stmt = $pdo->prepare($sql);
        $stmt->execute([$id]);
        $c = $stmt->fetch();
        if (!$c) jsonResponse(['error' => 'Cliente não encontrado.'], 404);
        $hasSenha = !empty($c['senha_gov']);
        $c['tem_senha_gov'] = $hasSenha;
        $c['senha_gov'] = $hasSenha ? '••••••••' : null;
        if (empty($c['nome_completo']) && !empty($c['nome'])) {
            $c['nome_completo'] = $c['nome'];
        }
        if (empty($c['nome']) && !empty($c['nome_completo'])) {
            $c['nome'] = $c['nome_completo'];
        }

        // Buscar propriedades vinculadas do cliente
        $stmtP = $pdo->prepare("SELECT p.id, COALESCE(p.nome_propriedade, p.nome) as nome_propriedade, p.municipio, COALESCE(pc.percentual_participacao, 100) as percentual_participacao
                                FROM propriedade_clientes pc
                                JOIN propriedades p ON pc.propriedade_id = p.id
                                WHERE pc.cliente_id = ?");
        $stmtP->execute([$id]);
        $c['propriedades'] = $stmtP->fetchAll();

        // Buscar documentos do cliente
        $stmtD = $pdo->prepare("SELECT * FROM cliente_documentos WHERE cliente_id = ? ORDER BY id DESC");
        $stmtD->execute([$id]);
        $c['documentos'] = $stmtD->fetchAll();

        jsonResponse($c);
    }

    // GET /clientes (Lista completa)
    if ($method === 'GET' && !$id) {
        $sql = "SELECT c.*, 
                       p.nome as nome_completo,
                       p.nome,
                       p.cpf_cnpj,
                       p.rg,
                       p.rg as rg_ie,
                       p.genero,
                       p.nacionalidade,
                       p.profissao, 
                       p.estado_civil,
                       p.regime_bens,
                       p.endereco_completo,
                       p.endereco_sem_numero,
                       p.numero_endereco,
                       p.bairro,
                       p.nome_conjuge, 
                       p.cpf_conjuge,
                       p.rg_conjuge,
                       p.genero_conjuge,
                       p.nacionalidade_conjuge,
                       p.profissao_conjuge,
                       p.rg_orgao_conjuge,
                       p.rg_uf_conjuge,
                       p.data_casamento,
                       p.cartorio_casamento,
                       p.livro_casamento,
                       p.folha_casamento,
                       p.termo_casamento,
                       p.tipo_pessoa,
                       p.razao_social,
                       p.nome_fantasia,
                       p.inscricao_estadual,
                       p.inscricao_municipal,
                       p.representante_legal_id,
                       rep.nome as representante_legal_nome,
                       p.cnh_numero,
                       p.cnh_categoria,
                       p.cnh_validade,
                       p.cnh_orgao_uf,
                       p.rg_orgao,
                       p.rg_uf,
                       p.naturalidade,
                       p.certidao_casamento_matricula,
                       (SELECT COUNT(*) FROM propriedades pr
                        WHERE pr.id IN (SELECT propriedade_id FROM propriedade_proprietarios WHERE cliente_id = c.id)
                           OR pr.id IN (SELECT propriedade_id FROM propriedade_clientes WHERE cliente_id = c.id)
                       ) as total_propriedades,
                       (SELECT COUNT(*) FROM cliente_documentos cd WHERE cd.cliente_id = c.id OR cd.pessoa_id = c.pessoa_id) as total_documentos,
                       (SELECT COUNT(DISTINCT l.id) FROM levantamentos l WHERE l.propriedade_id IN (
                            SELECT propriedade_id FROM propriedade_proprietarios WHERE cliente_id = c.id
                            UNION
                            SELECT propriedade_id FROM propriedade_clientes WHERE cliente_id = c.id
                        )) as total_levantamentos
                FROM clientes c
                JOIN pessoas p ON c.pessoa_id = p.id
                LEFT JOIN pessoas rep ON p.representante_legal_id = rep.id
                ORDER BY p.nome ASC";
        $stmt = $pdo->query($sql);
        $clientes = [];
        while ($c = $stmt->fetch()) {
            $hasSenha = !empty($c['senha_gov']);
            $c['tem_senha_gov'] = $hasSenha;
            $c['senha_gov'] = $hasSenha ? '••••••••' : null;
            if (empty($c['nome_completo']) && !empty($c['nome'])) {
                $c['nome_completo'] = $c['nome'];
            }
            if (empty($c['nome']) && !empty($c['nome_completo'])) {
                $c['nome'] = $c['nome_completo'];
            }
            $clientes[] = $c;
        }
        jsonResponse($clientes);
    }

    // POST /clientes/excluir-lote
    if ($method === 'POST' && $subAction === 'excluir-lote') {
        $input = getJsonInput();
        $ids = is_array($input['cliente_ids'] ?? null) ? $input['cliente_ids'] : [];
        $sucessos = 0;
        $erros = [];
        $pdo->beginTransaction();
        try {
            foreach ($ids as $cid) {
                $cid = (int)$cid;
                if (!$cid) continue;
                [$erro] = excluirClienteCompleto($pdo, $cid, $usuarioAuditoria);
                if ($erro !== null) {
                    $erros[] = "Cliente ID {$cid}: {$erro}";
                    continue;
                }
                $sucessos++;
            }
            $pdo->commit();
            touchCloudSyncTimestamp($pdo);
            jsonResponse([
                'sucessos' => $sucessos,
                'erros' => $erros,
                'total_processado' => count($ids),
                'message' => "{$sucessos} cliente(s) excluído(s) com sucesso!"
            ]);
        } catch (Exception $e) {
            $pdo->rollBack();
            jsonResponse(['error' => 'Erro ao excluir clientes em lote: ' . $e->getMessage()], 500);
        }
    }

    // POST /clientes
    if ($method === 'POST' && !$id) {
        $input = getJsonInput();
        $nome = trim((string)($input['nome_completo'] ?? $input['nome'] ?? $input['razao_social'] ?? ''));
        if (empty($nome)) jsonResponse(['error' => 'Nome do cliente é obrigatório.'], 400);

        $docNormalizado = limparDocumentoCliente($input['cpf_cnpj'] ?? null);
        if (!validarCpfCnpj($docNormalizado)) jsonResponse(['error' => 'CPF/CNPJ inválido'], 400);
        $pessoaExistenteId = null;
        if ($docNormalizado !== null) {
            $stDoc = $pdo->prepare("SELECT id FROM pessoas WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ? LIMIT 1");
            $stDoc->execute([$docNormalizado]);
            $achada = $stDoc->fetchColumn();
            if ($achada) {
                $stJaCliente = $pdo->prepare("SELECT COUNT(*) FROM clientes WHERE pessoa_id = ?");
                $stJaCliente->execute([(int)$achada]);
                if ((int)$stJaCliente->fetchColumn() > 0) jsonResponse(['error' => 'CPF/CNPJ já cadastrado'], 400);
                $pessoaExistenteId = (int)$achada; // pessoa que já existia só como confrontante
            }
        }

        $pdo->beginTransaction();
        try {
            $tipoPessoa = $input['tipo_pessoa'] ?? 'PF';
            $razaoSocial = $tipoPessoa === 'PJ' ? ($input['razao_social'] ?? $nome) : ($input['razao_social'] ?? null);

            if ($pessoaExistenteId !== null) {
                $pessoaId = $pessoaExistenteId;
            } else {
            $stmtP = $pdo->prepare("INSERT INTO pessoas (
                nome, cpf_cnpj, rg, genero, nacionalidade, profissao, estado_civil, regime_bens, endereco_completo,
                nome_conjuge, cpf_conjuge, rg_conjuge, genero_conjuge, nacionalidade_conjuge, profissao_conjuge,
                tipo_pessoa, razao_social, nome_fantasia, inscricao_estadual, inscricao_municipal, representante_legal_id,
                cnh_numero, cnh_categoria, cnh_validade, cnh_orgao_uf, rg_orgao, rg_uf, naturalidade, certidao_casamento_matricula,
                rg_orgao_conjuge, rg_uf_conjuge, data_casamento, cartorio_casamento, livro_casamento, folha_casamento, termo_casamento,
                bairro, endereco_sem_numero, numero_endereco
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?
            )");
            $stmtP->execute([
                $nome,
                $docNormalizado,
                emptyToNull($input['rg'] ?? $input['rg_ie'] ?? null),
                emptyToNull($input['genero'] ?? $input['sexo'] ?? 'M'),
                emptyToNull($input['nacionalidade'] ?? null),
                emptyToNull($input['profissao'] ?? null),
                emptyToNull($input['estado_civil'] ?? null),
                emptyToNull($input['regime_bens'] ?? null),
                emptyToNull($input['endereco_completo'] ?? null),
                emptyToNull($input['nome_conjuge'] ?? null),
                normalizarCampoCliente('cpf_conjuge', $input['cpf_conjuge'] ?? null),
                emptyToNull($input['rg_conjuge'] ?? null),
                emptyToNull($input['genero_conjuge'] ?? null),
                emptyToNull($input['nacionalidade_conjuge'] ?? null),
                emptyToNull($input['profissao_conjuge'] ?? null),
                emptyToNull($tipoPessoa),
                emptyToNull($razaoSocial),
                emptyToNull($input['nome_fantasia'] ?? null),
                emptyToNull($input['inscricao_estadual'] ?? null),
                emptyToNull($input['inscricao_municipal'] ?? null),
                !empty($input['representante_legal_id']) ? (int)$input['representante_legal_id'] : null,
                emptyToNull($input['cnh_numero'] ?? null),
                emptyToNull($input['cnh_categoria'] ?? null),
                emptyToNull($input['cnh_validade'] ?? null),
                emptyToNull($input['cnh_orgao_uf'] ?? null),
                emptyToNull($input['rg_orgao'] ?? null),
                emptyToNull($input['rg_uf'] ?? null),
                emptyToNull($input['naturalidade'] ?? null),
                emptyToNull($input['certidao_casamento_matricula'] ?? null),
                emptyToNull($input['rg_orgao_conjuge'] ?? null),
                emptyToNull($input['rg_uf_conjuge'] ?? null),
                emptyToNull($input['data_casamento'] ?? null),
                emptyToNull($input['cartorio_casamento'] ?? null),
                emptyToNull($input['livro_casamento'] ?? null),
                emptyToNull($input['folha_casamento'] ?? null),
                emptyToNull($input['termo_casamento'] ?? null),
                emptyToNull($input['bairro'] ?? null),
                emptyToNull($input['endereco_sem_numero'] ?? null),
                emptyToNull($input['numero_endereco'] ?? null)
            ]);
            $pessoaId = (int)$pdo->lastInsertId();
            }

            $senhaBruta = trim((string)($input['senha_gov'] ?? ''));
            $senhaCifrada = ($senhaBruta !== '' && $senhaBruta !== '••••••••') ? encryptGovPassword($senhaBruta) : null;
            $stmtC = $pdo->prepare("INSERT INTO clientes (pessoa_id, profissional_id, data_nascimento_fundacao, email, telefone, cidade, estado, cep, sexo, senha_gov, metadados) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)");
            $stmtC->execute([
                $pessoaId,
                !empty($input['profissional_id']) ? (int)$input['profissional_id'] : null,
                emptyToNull($input['data_nascimento_fundacao'] ?? null),
                emptyToNull($input['email'] ?? null),
                emptyToNull($input['telefone'] ?? null),
                emptyToNull($input['cidade'] ?? null),
                emptyToNull($input['estado'] ?? null),
                emptyToNull($input['cep'] ?? null),
                emptyToNull($input['sexo'] ?? ($input['genero'] ?? 'M')),
                $senhaCifrada,
                !empty($input['metadados']) ? (is_string($input['metadados']) ? $input['metadados'] : json_encode($input['metadados'], JSON_UNESCAPED_UNICODE)) : null
            ]);
            $clienteId = (int)$pdo->lastInsertId();
            touchCloudSyncTimestamp($pdo);
            $pdo->commit();
            jsonResponse(['id' => $clienteId, 'message' => 'Cliente cadastrado com sucesso!'], 201);
        } catch (Exception $e) {
            $pdo->rollBack();
            jsonResponse(['error' => 'Erro ao salvar cliente: ' . $e->getMessage()], 500);
        }
    }

    // PUT /clientes/{id}
    // Atualização parcial: chave ausente do JSON = mantém; chave presente (inclusive null/"") = grava, e a
    // mudança entra em cliente_historico_logs. Senha GOV: "" remove, a máscara "••••••••" mantém.
    if ($method === 'PUT' && $id) {
        $input = getJsonInput();
        $stmtC = $pdo->prepare("SELECT * FROM clientes WHERE id = ?");
        $stmtC->execute([$id]);
        $cliAtual = $stmtC->fetch();
        if (!$cliAtual) jsonResponse(['error' => 'Cliente não encontrado.'], 404);
        $pessoaId = (int)$cliAtual['pessoa_id'];
        $stmtPe = $pdo->prepare("SELECT * FROM pessoas WHERE id = ?");
        $stmtPe->execute([$pessoaId]);
        $pesAtual = $stmtPe->fetch() ?: [];

        // Um nome só pode ser trocado por outro nome (a coluna é NOT NULL)
        $nome = trim((string)($input['nome_completo'] ?? $input['nome'] ?? $input['razao_social'] ?? ''));

        // Monta os SET a partir das colunas permitidas (nomes de coluna vêm das listas fixas, nunca do JSON)
        $setP = [];
        $parP = [];
        $mudancas = [];
        if ($nome !== '' && (string)($pesAtual['nome'] ?? '') !== $nome) {
            $setP[] = '`nome` = ?';
            $parP[] = $nome;
            $mudancas[] = ['nome_completo', (string)($pesAtual['nome'] ?? ''), $nome];
        }
        foreach (camposPessoaCliente() as $coluna => $chaves) {
            $chave = null;
            foreach ($chaves as $k) {
                if (array_key_exists($k, $input)) { $chave = $k; break; }
            }
            if ($chave === null) continue;
            $novo = normalizarCampoCliente($coluna, $input[$chave]);
            $antes = textoParaHistorico($coluna, $pesAtual[$coluna] ?? null);
            $depois = textoParaHistorico($coluna, $novo);
            if ($coluna === 'cpf_cnpj' && !validarCpfCnpj($novo)) jsonResponse(['error' => 'CPF/CNPJ inválido'], 400);
            if ($antes === $depois) continue;
            $setP[] = "`{$coluna}` = ?";
            $parP[] = $novo;
            $mudancas[] = [$chaves[0], $antes, $depois];
        }

        $setC = [];
        $parC = [];
        foreach (camposClienteCliente() as $coluna => $chaves) {
            $chave = null;
            foreach ($chaves as $k) {
                if (array_key_exists($k, $input)) { $chave = $k; break; }
            }
            if ($chave === null) continue;
            $novo = normalizarCampoCliente($coluna, $input[$chave]);
            $antes = textoParaHistorico($coluna, $cliAtual[$coluna] ?? null);
            $depois = textoParaHistorico($coluna, $novo);
            if ($antes === $depois) continue;
            $setC[] = "`{$coluna}` = ?";
            $parC[] = $novo;
            // sexo já entra no histórico pela coluna genero de pessoas
            if ($coluna !== 'sexo') $mudancas[] = [$chaves[0], $antes, $depois];
        }

        if (array_key_exists('metadados', $input)) {
            $meta = $input['metadados'];
            $setC[] = '`metadados` = ?';
            $parC[] = empty($meta) ? null : (is_string($meta) ? $meta : json_encode($meta, JSON_UNESCAPED_UNICODE));
        }

        $mudancaSenha = null;
        $senhaEnviada = $input['senha_gov'] ?? null;
        if (array_key_exists('senha_gov', $input) && $senhaEnviada !== null && $senhaEnviada !== '••••••••') {
            $senhaEnviada = trim((string)$senhaEnviada);
            $tinhaSenha = !empty($cliAtual['senha_gov']);
            if ($senhaEnviada === '') {
                if ($tinhaSenha) {
                    $setC[] = '`senha_gov` = NULL';
                    $mudancaSenha = ['[CONFIDENCIAL]', '[REMOVIDA]'];
                }
            } else {
                $setC[] = '`senha_gov` = ?';
                $parC[] = encryptGovPassword($senhaEnviada);
                $mudancaSenha = [$tinhaSenha ? '[CONFIDENCIAL]' : '[VAZIO]', '[ALTERADA]'];
            }
        }

        // Duplicidade: o documento novo não pode ser de outro cliente nem de outra pessoa (ex.: confrontante)
        $novoDoc = array_key_exists('cpf_cnpj', $input) ? limparDocumentoCliente($input['cpf_cnpj']) : null;
        if ($novoDoc !== null) {
            $stDup = $pdo->prepare("SELECT id FROM pessoas WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ? AND id <> ? LIMIT 1");
            $stDup->execute([$novoDoc, $pessoaId]);
            $outraPessoa = $stDup->fetchColumn();
            if ($outraPessoa) {
                $stCli = $pdo->prepare("SELECT COUNT(*) FROM clientes WHERE pessoa_id = ?");
                $stCli->execute([(int)$outraPessoa]);
                $msg = (int)$stCli->fetchColumn() > 0
                    ? 'CPF/CNPJ já cadastrado para outro cliente'
                    : 'CPF/CNPJ já cadastrado para outra pessoa (por exemplo, um confrontante)';
                jsonResponse(['error' => $msg], 400);
            }
        }

        $pdo->beginTransaction();
        try {
            if ($setP) {
                $pdo->prepare('UPDATE pessoas SET ' . implode(', ', $setP) . ' WHERE id = ?')->execute(array_merge($parP, [$pessoaId]));
            }
            if ($setC) {
                $pdo->prepare('UPDATE clientes SET ' . implode(', ', $setC) . ' WHERE id = ?')->execute(array_merge($parC, [$id]));
            }
            foreach ($mudancas as [$campo, $antes, $depois]) {
                registrarHistoricoCliente($pdo, $id, $campo, $antes, $depois);
            }
            if ($mudancaSenha !== null) {
                registrarHistoricoCliente($pdo, $id, 'senha_gov', $mudancaSenha[0], $mudancaSenha[1]);
            }

            touchCloudSyncTimestamp($pdo);
            $pdo->commit();
            jsonResponse(['id' => $id, 'message' => 'Cliente atualizado com sucesso!']);
        } catch (Exception $e) {
            if ($pdo->inTransaction()) $pdo->rollBack();
            jsonResponse(['error' => 'Erro ao atualizar cliente: ' . $e->getMessage()], 500);
        }
    }

    // DELETE /clientes/{id}
    if ($method === 'DELETE' && $id) {
        $pdo->beginTransaction();
        try {
            [$erro, $status] = excluirClienteCompleto($pdo, $id, $usuarioAuditoria);
            if ($erro !== null) {
                $pdo->rollBack();
                jsonResponse(['error' => $erro], $status);
            }
            $pdo->commit();
        } catch (Exception $e) {
            if ($pdo->inTransaction()) $pdo->rollBack();
            jsonResponse(['error' => 'Erro ao excluir cliente: ' . $e->getMessage()], 500);
        }
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Cliente excluído com sucesso!']);
    }
}

// 2. ROTAS DE MUNICÍPIOS E RIs (CNS XX.XXX-X + OFÍCIO, N:M)
function ggSemAcentoLower(?string $texto): string {
    $t = trim((string)($texto ?? ''));
    if ($t === '') return '';
    static $mapa = [
        'á'=>'a','à'=>'a','ã'=>'a','â'=>'a','ä'=>'a','Á'=>'a','À'=>'a','Ã'=>'a','Â'=>'a','Ä'=>'a',
        'é'=>'e','è'=>'e','ê'=>'e','ë'=>'e','É'=>'e','È'=>'e','Ê'=>'e','Ë'=>'e',
        'í'=>'i','ì'=>'i','î'=>'i','ï'=>'i','Í'=>'i','Ì'=>'i','Î'=>'i','Ï'=>'i',
        'ó'=>'o','ò'=>'o','õ'=>'o','ô'=>'o','ö'=>'o','Ó'=>'o','Ò'=>'o','Õ'=>'o','Ô'=>'o','Ö'=>'o',
        'ú'=>'u','ù'=>'u','û'=>'u','ü'=>'u','Ú'=>'u','Ù'=>'u','Û'=>'u','Ü'=>'u',
        'ç'=>'c','Ç'=>'c','ñ'=>'n','Ñ'=>'n'
    ];
    return strtolower(strtr($t, $mapa));
}

function ggValidarNormalizarCns(?string $valor): ?string {
    $bruto = trim((string)($valor ?? ''));
    if ($bruto === '') return null;
    $digitos = preg_replace('/\D/', '', $bruto);
    if ($digitos === '') return null;
    if (strlen($digitos) !== 6) {
        jsonResponse(['error' => 'O código CNS do RI deve conter 6 dígitos no formato XX.XXX-X.'], 400);
    }
    return substr($digitos, 0, 2) . '.' . substr($digitos, 2, 3) . '-' . substr($digitos, 5, 1);
}

function ggVincularRiMunicipio(PDO $pdo, string $municipio, string $uf, ?string $cns, ?string $oficio, string $cartorioLegado = ''): array {
    $mun = trim($municipio);
    $ufNorm = strtoupper(trim($uf));
    $oficioClean = trim((string)($oficio ?? ''));
    $cnsNorm = ggValidarNormalizarCns($cns);
    if ($mun === '' || strlen($ufNorm) !== 2) return [null, $oficioClean];

    if ($cnsNorm !== null) {
        $stRi = $pdo->prepare("INSERT INTO cartorios_ri (cns, oficio) VALUES (?, ?) ON DUPLICATE KEY UPDATE oficio = IF(TRIM(VALUES(oficio)) <> '', VALUES(oficio), oficio)");
        $stRi->execute([$cnsNorm, $oficioClean]);
        $stSelRi = $pdo->prepare("SELECT oficio FROM cartorios_ri WHERE cns = ? LIMIT 1");
        $stSelRi->execute([$cnsNorm]);
        $ofFinal = trim((string)($stSelRi->fetchColumn() ?: '')) ?: $oficioClean;
        $label = $ofFinal !== '' ? "{$ofFinal} - CNS {$cnsNorm}" : "CNS {$cnsNorm}";

        $chaveAlvo = ggSemAcentoLower($mun);
        $stBusca = $pdo->prepare("SELECT id, municipio FROM municipio_cartorios WHERE uf = ? AND cns = ?");
        $stBusca->execute([$ufNorm, $cnsNorm]);
        $existenteId = null;
        foreach ($stBusca->fetchAll() as $rowMc) {
            if (ggSemAcentoLower($rowMc['municipio'] ?? '') === $chaveAlvo) {
                $existenteId = (int)$rowMc['id'];
                break;
            }
        }
        if ($existenteId) {
            $pdo->prepare("UPDATE municipio_cartorios SET oficio = ?, cartorio = ? WHERE id = ?")
                ->execute([$ofFinal, $label, $existenteId]);
        } else {
            $pdo->prepare("INSERT INTO municipio_cartorios (municipio, uf, cns, oficio, cartorio) VALUES (?, ?, ?, ?, ?) ON DUPLICATE KEY UPDATE oficio = VALUES(oficio), cartorio = VALUES(cartorio)")
                ->execute([$mun, $ufNorm, $cnsNorm, $ofFinal, $label]);
        }
        $pdo->prepare("DELETE FROM municipio_cartorios WHERE LOWER(municipio) = LOWER(?) AND uf = ? AND cns = ''")
            ->execute([$mun, $ufNorm]);
        return [$cnsNorm, $ofFinal];
    }

    $legado = trim($cartorioLegado);
    if ($legado !== '') {
        $pdo->prepare("INSERT INTO municipio_cartorios (municipio, uf, cns, oficio, cartorio) VALUES (?, ?, '', ?, ?) ON DUPLICATE KEY UPDATE oficio = VALUES(oficio), cartorio = VALUES(cartorio)")
            ->execute([$mun, $ufNorm, $oficioClean, $legado]);
    }
    return [null, $oficioClean];
}

if ($route === '/municipios-cartorios') {
    if ($method === 'GET') {
        $rowsMc = $pdo->query("
            SELECT TRIM(mc.municipio) AS municipio, UPPER(TRIM(mc.uf)) AS uf,
                   TRIM(COALESCE(mc.cns, '')) AS cns,
                   COALESCE(NULLIF(TRIM(cr.oficio), ''), TRIM(COALESCE(mc.oficio, ''))) AS oficio,
                   TRIM(COALESCE(mc.cartorio, '')) AS cartorio
            FROM municipio_cartorios mc
            LEFT JOIN cartorios_ri cr ON cr.cns = mc.cns
            WHERE TRIM(COALESCE(mc.municipio, '')) <> ''
        ")->fetchAll();
        $rowsProps = $pdo->query("
            SELECT TRIM(p.municipio) AS municipio, UPPER(TRIM(p.uf)) AS uf,
                   TRIM(COALESCE(p.cns_ri, '')) AS cns_ri,
                   COALESCE(NULLIF(TRIM(cr.oficio), ''), TRIM(COALESCE(p.oficio_ri, ''))) AS oficio_ri
            FROM propriedades p
            LEFT JOIN cartorios_ri cr ON cr.cns = p.cns_ri
            WHERE TRIM(COALESCE(p.municipio, '')) <> ''
        ")->fetchAll();

        $mapa = [];
        $garantir = function(string $mun, string $uf) use (&$mapa) {
            $k = ggSemAcentoLower($mun) . '|' . strtoupper(trim($uf));
            if (!isset($mapa[$k])) {
                $mapa[$k] = ['municipio' => trim($mun), 'uf' => strtoupper(trim($uf)), 'ris' => [], 'cartorio' => ''];
            }
            return $k;
        };

        foreach ($rowsMc as $r) {
            $k = $garantir((string)$r['municipio'], (string)$r['uf']);
            $cns = trim((string)$r['cns']);
            $of = trim((string)$r['oficio']);
            if ($cns !== '') {
                if (!isset($mapa[$k]['ris'][$cns]) || ($of !== '' && $mapa[$k]['ris'][$cns]['oficio'] === '')) {
                    $mapa[$k]['ris'][$cns] = ['cns' => $cns, 'oficio' => $of];
                }
            } elseif (!empty($r['cartorio'])) {
                $mapa[$k]['cartorio'] = $r['cartorio'];
            }
        }
        foreach ($rowsProps as $r) {
            $k = $garantir((string)$r['municipio'], (string)$r['uf']);
            $cns = trim((string)$r['cns_ri']);
            $of = trim((string)$r['oficio_ri']);
            if ($cns !== '') {
                if (!isset($mapa[$k]['ris'][$cns]) || ($of !== '' && $mapa[$k]['ris'][$cns]['oficio'] === '')) {
                    $mapa[$k]['ris'][$cns] = ['cns' => $cns, 'oficio' => $of];
                }
            }
        }

        $saida = [];
        foreach ($mapa as $entry) {
            $ris = array_values($entry['ris']);
            usort($ris, function($a, $b) {
                $cmp = strcmp(ggSemAcentoLower($a['oficio']), ggSemAcentoLower($b['oficio']));
                return $cmp !== 0 ? $cmp : strcmp($a['cns'], $b['cns']);
            });
            $resumo = $entry['cartorio'] !== '' ? $entry['cartorio'] : null;
            if (count($ris) === 1) {
                $r0 = $ris[0];
                $resumo = $r0['oficio'] !== '' ? "{$r0['oficio']} · CNS {$r0['cns']}" : "CNS {$r0['cns']}";
            } elseif (count($ris) > 1) {
                $resumo = count($ris) . ' RIs (' . implode(', ', array_column($ris, 'cns')) . ')';
            }
            $saida[] = ['municipio' => $entry['municipio'], 'uf' => $entry['uf'], 'ris' => $ris, 'cartorio' => $resumo];
        }
        usort($saida, fn($a, $b) => strcmp(ggSemAcentoLower($a['municipio']), ggSemAcentoLower($b['municipio'])) ?: strcmp($a['uf'], $b['uf']));
        jsonResponse($saida);
    }

    if ($method === 'PUT') {
        $input = getJsonInput();
        $mun = trim((string)($input['municipio'] ?? ''));
        $uf = strtoupper(trim((string)($input['uf'] ?? '')));
        if ($mun === '' || strlen($uf) !== 2) {
            jsonResponse(['error' => 'Município e UF (2 letras) são obrigatórios.'], 400);
        }
        [$cnsNorm, $ofFinal] = ggVincularRiMunicipio($pdo, $mun, $uf, $input['cns'] ?? null, $input['oficio'] ?? null, (string)($input['cartorio'] ?? ''));
        jsonResponse(['message' => 'Cartório/RI do município salvo.', 'cns' => $cnsNorm, 'oficio' => $ofFinal]);
    }

    if ($method === 'DELETE') {
        $mun = trim((string)($_GET['municipio'] ?? ''));
        $uf = strtoupper(trim((string)($_GET['uf'] ?? '')));
        $cns = isset($_GET['cns']) && trim((string)$_GET['cns']) !== '' ? ggValidarNormalizarCns((string)$_GET['cns']) : '';
        if ($mun === '' || strlen($uf) !== 2) {
            jsonResponse(['error' => 'Município e UF válidos são obrigatórios.'], 400);
        }
        $chave = ggSemAcentoLower($mun);
        if ($cns !== '') {
            $st = $pdo->prepare("SELECT id, municipio FROM municipio_cartorios WHERE uf = ? AND cns = ?");
            $st->execute([$uf, $cns]);
        } else {
            $st = $pdo->prepare("SELECT id, municipio FROM municipio_cartorios WHERE uf = ?");
            $st->execute([$uf]);
        }
        $ids = [];
        foreach ($st->fetchAll() as $row) {
            if (ggSemAcentoLower($row['municipio'] ?? '') === $chave) $ids[] = (int)$row['id'];
        }
        if ($ids) {
            $ph = implode(',', array_fill(0, count($ids), '?'));
            $pdo->prepare("DELETE FROM municipio_cartorios WHERE id IN ({$ph})")->execute($ids);
        }
        jsonResponse(['message' => 'Vínculo de RI removido do município.']);
    }
}

// 2. ROTAS DE PROPRIEDADES
if (preg_match('#^/propriedades(?:/([0-9]+))?(?:/([a-zA-Z0-9_-]+)(?:/([0-9]+))?)?$#', $route, $matches)) {
    $propId = isset($matches[1]) && $matches[1] !== '' ? (int)$matches[1] : null;
    $subResource = isset($matches[2]) ? $matches[2] : null;
    $subId = isset($matches[3]) && $matches[3] !== '' ? (int)$matches[3] : null;

    // GET /propriedades/{id}/matriculas
    if ($method === 'GET' && $propId && $subResource === 'matriculas') {
        $stmt = $pdo->prepare("SELECT m.*, d.nome as desenho_nome, d.codigo_sigef as desenho_codigo_sigef, d.area_sigef_ha as desenho_area_sigef_ha, COALESCE(m.numero, m.numero_matricula) as numero, COALESCE(m.numero_matricula, m.numero) as numero_matricula FROM matriculas m LEFT JOIN desenhos d ON m.desenho_id = d.id WHERE m.propriedade_id = ?");
        $stmt->execute([$propId]);
        jsonResponse(ordenarMatriculas($stmt->fetchAll()));
    }

    // GET /propriedades/{id}/desenhos
    if ($method === 'GET' && $propId && $subResource === 'desenhos') {
        $stDes = $pdo->prepare("SELECT id, propriedade_id, nome, codigo_sigef, area_sigef_ha, caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef, created_at FROM desenhos WHERE propriedade_id = ? ORDER BY id ASC");
        $stDes->execute([$propId]);
        $desenhos = $stDes->fetchAll();
        $stMat = $pdo->prepare("SELECT id, propriedade_id, desenho_id, COALESCE(numero_matricula, numero) as numero_matricula, denominacao, area_ha, area_sigef_ha FROM matriculas WHERE propriedade_id = ? ORDER BY id ASC");
        $stMat->execute([$propId]);
        $matsPorDes = [];
        foreach ($stMat->fetchAll() as $m) {
            if (!empty($m['desenho_id'])) {
                $matsPorDes[(int)$m['desenho_id']][] = $m;
            }
        }
        foreach ($desenhos as &$d) {
            $did = (int)$d['id'];
            $d['matriculas'] = ordenarMatriculas($matsPorDes[$did] ?? []);
            $d['qtd_matriculas'] = count($d['matriculas']);
            $d['compartilhado'] = $d['qtd_matriculas'] > 1;
            $stC = $pdo->prepare("SELECT (SELECT COUNT(*) FROM pontos WHERE desenho_id = ?) as pts, (SELECT COUNT(*) FROM segmentos WHERE desenho_id = ?) as segs, (SELECT COUNT(*) FROM banco_pontos WHERE desenho_id = ?) as bps");
            $stC->execute([$did, $did, $did]);
            $cnt = $stC->fetch();
            $d['qtd_pontos'] = (int)($cnt['pts'] ?? 0);
            $d['qtd_segmentos'] = (int)($cnt['segs'] ?? 0);
            $d['qtd_banco_pontos'] = (int)($cnt['bps'] ?? 0);
        }
        unset($d);
        jsonResponse($desenhos);
    }

    // POST /propriedades/{id}/matriculas
    if ($method === 'POST' && $propId && $subResource === 'matriculas') {
        $input = getJsonInput();
        $numero = trim($input['numero'] ?? ($input['numero_matricula'] ?? ''));
        $area = (float)($input['area_registrada_ha'] ?? ($input['area_ha'] ?? 0));
        $areaSigefRaw = isset($input['area_sigef_ha']) && $input['area_sigef_ha'] !== '' ? (float)$input['area_sigef_ha'] : null;
        $areaSigef = ($areaSigefRaw !== null && $areaSigefRaw > 0) ? round($areaSigefRaw, 4) : null;
        $valorItr = isset($input['valor_itr']) && $input['valor_itr'] !== '' ? (float)$input['valor_itr'] : null;
        $desenhoId = isset($input['desenho_id']) && $input['desenho_id'] !== '' ? (int)$input['desenho_id'] : null;
        $matOrigem = isset($input['matricula_origem_desenho_id']) && $input['matricula_origem_desenho_id'] !== '' ? (int)$input['matricula_origem_desenho_id'] : null;

        if ($desenhoId !== null) {
            $stChk = $pdo->prepare("SELECT propriedade_id FROM desenhos WHERE id = ?");
            $stChk->execute([$desenhoId]);
            $dRow = $stChk->fetch();
            if (!$dRow || (int)$dRow['propriedade_id'] !== (int)$propId) {
                jsonResponse(['error' => 'O desenho informado não pertence a esta propriedade.'], 400);
            }
        } elseif ($matOrigem !== null) {
            $stOrig = $pdo->prepare("SELECT propriedade_id, desenho_id FROM matriculas WHERE id = ?");
            $stOrig->execute([$matOrigem]);
            $oRow = $stOrig->fetch();
            if (!$oRow || (int)$oRow['propriedade_id'] !== (int)$propId) {
                jsonResponse(['error' => 'A matrícula de origem deve pertencer à mesma propriedade.'], 400);
            }
            if (!empty($oRow['desenho_id'])) {
                $desenhoId = (int)$oRow['desenho_id'];
            } else {
                $pdo->prepare("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)")->execute([$propId]);
                $desenhoId = (int)$pdo->lastInsertId();
                $pdo->prepare("UPDATE matriculas SET desenho_id = ? WHERE id = ?")->execute([$desenhoId, $matOrigem]);
            }
        } else {
            $pdo->prepare("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)")->execute([$propId]);
            $desenhoId = (int)$pdo->lastInsertId();
        }

        $georref = isset($input['georreferenciamento']) && trim((string)$input['georreferenciamento']) !== '' ? trim((string)$input['georreferenciamento']) : null;
        $stmt = $pdo->prepare("INSERT INTO matriculas (propriedade_id, desenho_id, numero, numero_matricula, livro, folha, cartorio, area_ha, area_sigef_ha, perimetro_m, ccir, itr, valor_itr, denominacao, georreferenciamento, matricula_origem_desenho_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)");
        $stmt->execute([
            $propId,
            $desenhoId,
            $numero,
            $numero,
            $input['livro'] ?? null,
            $input['folha'] ?? null,
            $input['cartorio'] ?? null,
            $area,
            $areaSigef,
            (float)($input['perimetro_m'] ?? 0),
            $input['codigo_ccir'] ?? ($input['ccir'] ?? null),
            $input['codigo_itr'] ?? ($input['itr'] ?? null),
            $valorItr,
            $input['denominacao_gleba'] ?? ($input['denominacao'] ?? null),
            $georref,
        ]);
        $newMatId = (int)$pdo->lastInsertId();
        if (ggPareceCodigoSigef($georref)) {
            ggSincronizarSigefNoDesenho($pdo, $desenhoId, $georref, $newMatId, false);
        } elseif ($georref === null) {
            ggSincronizarSigefNoDesenho($pdo, $desenhoId, null, null, true);
        }
        ggSincronizarAreaSigefNoDesenho($pdo, $desenhoId, $areaSigef, $areaSigef !== null ? $newMatId : null, true);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['id' => $newMatId, 'desenho_id' => $desenhoId, 'message' => 'Matrícula criada com sucesso!'], 201);
    }

    // GET /propriedades/{id}/proprietarios (ou /clientes)
    if ($method === 'GET' && $propId && in_array($subResource, ['proprietarios', 'clientes'])) {
        $stmt = $pdo->prepare("SELECT c.id, p.nome as nome_completo, p.nome, p.cpf_cnpj, 
                                      COALESCE(pp.proporcao, 100) as percentual_participacao,
                                      COALESCE(pp.proporcao, 100) as proporcao,
                                      c.telefone, c.email, pp.id as vinculo_id
                               FROM propriedade_proprietarios pp 
                               JOIN clientes c ON pp.cliente_id = c.id 
                               JOIN pessoas p ON c.pessoa_id = p.id 
                               WHERE pp.propriedade_id = ?
                               ORDER BY pp.id ASC");
        $stmt->execute([$propId]);
        $rows = $stmt->fetchAll();
        $unicos = [];
        foreach ($rows as $r) {
            $cid = (int)$r['id'];
            $unicos[$cid] = $r;
        }
        jsonResponse(array_values($unicos));
    }

    // POST /propriedades/{id}/proprietarios (ou /clientes)
    if ($method === 'POST' && $propId && in_array($subResource, ['proprietarios', 'clientes'])) {
        $input = getJsonInput();
        $cliId = (int)($input['cliente_id'] ?? 0);
        $prop = (float)($input['percentual_participacao'] ?? ($input['proporcao'] ?? 100));
        if ($cliId <= 0) {
            jsonResponse(['error' => 'Cliente inválido.'], 400);
        }

        // Validação da soma de participações não exceder 100%
        $stSoma = $pdo->prepare("SELECT SUM(proporcao) as soma FROM propriedade_proprietarios WHERE propriedade_id = ? AND cliente_id != ?");
        $stSoma->execute([$propId, $cliId]);
        $somaOutros = (float)($stSoma->fetchColumn() ?: 0);
        if (round($somaOutros + $prop, 4) > 100.0001) {
            $restante = max(0.0, round(100.0 - $somaOutros, 2));
            jsonResponse(['error' => "Participação inválida. A soma não pode exceder 100%. Restante disponível: {$restante}%"], 400);
        }

        // Idempotência / Unicidade: atualiza se já existir ou insere se novo
        $stCheck = $pdo->prepare("SELECT id FROM propriedade_proprietarios WHERE propriedade_id = ? AND cliente_id = ? LIMIT 1");
        $stCheck->execute([$propId, $cliId]);
        $existenteId = $stCheck->fetchColumn();

        if ($existenteId) {
            $stmt = $pdo->prepare("UPDATE propriedade_proprietarios SET proporcao = ? WHERE id = ?");
            $stmt->execute([$prop, $existenteId]);
            $pdo->prepare("DELETE FROM propriedade_proprietarios WHERE propriedade_id = ? AND cliente_id = ? AND id != ?")->execute([$propId, $cliId, $existenteId]);
        } else {
            $stmt = $pdo->prepare("INSERT INTO propriedade_proprietarios (propriedade_id, cliente_id, proporcao) VALUES (?, ?, ?)");
            $stmt->execute([$propId, $cliId, $prop]);
        }

        // Mantém sincronizada também a tabela espelho propriedade_clientes
        try {
            $stCheckPc = $pdo->prepare("SELECT id FROM propriedade_clientes WHERE propriedade_id = ? AND cliente_id = ? LIMIT 1");
            $stCheckPc->execute([$propId, $cliId]);
            $existPcId = $stCheckPc->fetchColumn();
            if ($existPcId) {
                $pdo->prepare("UPDATE propriedade_clientes SET percentual_participacao = ? WHERE id = ?")->execute([$prop, $existPcId]);
                $pdo->prepare("DELETE FROM propriedade_clientes WHERE propriedade_id = ? AND cliente_id = ? AND id != ?")->execute([$propId, $cliId, $existPcId]);
            } else {
                $pdo->prepare("INSERT INTO propriedade_clientes (propriedade_id, cliente_id, percentual_participacao) VALUES (?, ?, ?)")->execute([$propId, $cliId, $prop]);
            }
        } catch (Exception $ePc) {}

        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Proprietário vinculado com sucesso!'], 201);
    }

    // DELETE /propriedades/{id}/proprietarios/{cliId} (ou /clientes/{cliId})
    if ($method === 'DELETE' && $propId && in_array($subResource, ['proprietarios', 'clientes']) && $subId) {
        $stLap = $pdo->prepare("SELECT id FROM propriedade_proprietarios WHERE propriedade_id = ? AND cliente_id = ?");
        $stLap->execute([$propId, $subId]);
        foreach ($stLap->fetchAll(PDO::FETCH_COLUMN) as $lapId) {
            registrarLapide($pdo, 'propriedade_proprietarios', (int)$lapId);
        }
        $stmt = $pdo->prepare("DELETE FROM propriedade_proprietarios WHERE propriedade_id = ? AND cliente_id = ?");
        $stmt->execute([$propId, $subId]);

        try {
            $stLapPc = $pdo->prepare("SELECT id FROM propriedade_clientes WHERE propriedade_id = ? AND cliente_id = ?");
            $stLapPc->execute([$propId, $subId]);
            foreach ($stLapPc->fetchAll(PDO::FETCH_COLUMN) as $lapPcId) {
                registrarLapide($pdo, 'propriedade_clientes', (int)$lapPcId);
            }
            $pdo->prepare("DELETE FROM propriedade_clientes WHERE propriedade_id = ? AND cliente_id = ?")->execute([$propId, $subId]);
        } catch (Exception $ePc) {}

        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Proprietário desvinculado!']);
    }

    // GET /propriedades/{id}
    if ($method === 'GET' && $propId && !$subResource) {
        $stmt = $pdo->prepare("SELECT p.*, COALESCE(p.nome, p.nome_propriedade) as nome, COALESCE(p.nome_propriedade, p.nome) as nome_propriedade,
                                      (SELECT COUNT(*) FROM matriculas m WHERE m.propriedade_id = p.id) as total_matriculas,
                                      (SELECT COUNT(*) FROM levantamentos l WHERE l.propriedade_id = p.id) as total_levantamentos
                               FROM propriedades p WHERE p.id = ?");
        $stmt->execute([$propId]);
        $prop = $stmt->fetch();
        if (!$prop) {
            jsonResponse(['error' => 'Propriedade não encontrada.'], 404);
        }

        $stCli = $pdo->prepare("SELECT c.id, p.nome as nome_completo, p.cpf_cnpj, COALESCE(pp.proporcao, 100) as percentual_participacao
                                FROM propriedade_proprietarios pp
                                JOIN clientes c ON pp.cliente_id = c.id
                                JOIN pessoas p ON c.pessoa_id = p.id
                                WHERE pp.propriedade_id = ?
                                ORDER BY pp.id ASC");
        $stCli->execute([$propId]);
        $cliRows = $stCli->fetchAll();
        $clientesUnicos = [];
        $totalPart = 0.0;
        foreach ($cliRows as $cr) {
            $cid = (int)$cr['id'];
            if (!isset($clientesUnicos[$cid])) {
                $clientesUnicos[$cid] = [
                    'id' => $cid,
                    'nome_completo' => $cr['nome_completo'] ?? '',
                    'cpf_cnpj' => $cr['cpf_cnpj'] ?? '',
                    'percentual_participacao' => (float)$cr['percentual_participacao']
                ];
                $totalPart += (float)$cr['percentual_participacao'];
            }
        }
        $prop['clientes'] = array_values($clientesUnicos);
        $prop['total_proprietarios'] = count($prop['clientes']);
        $prop['total_participacao'] = round($totalPart, 2);
        $prop['composicao_completa'] = abs(round($totalPart, 4) - 100.0) <= 0.01;
        jsonResponse($prop);
    }

    // GET /propriedades
    if ($method === 'GET' && !$propId) {
        $sql = "SELECT p.*, COALESCE(p.nome, p.nome_propriedade) as nome, COALESCE(p.nome_propriedade, p.nome) as nome_propriedade,
                       (SELECT COUNT(*) FROM matriculas m WHERE m.propriedade_id = p.id) as total_matriculas,
                       (SELECT COUNT(*) FROM levantamentos l WHERE l.propriedade_id = p.id) as total_levantamentos
                FROM propriedades p ORDER BY p.id DESC";
        $stmt = $pdo->query($sql);
        $propriedades = $stmt->fetchAll();

        if (empty($propriedades)) {
            jsonResponse([]);
        }

        $pIds = array_column($propriedades, 'id');
        $inClause = implode(',', array_fill(0, count($pIds), '?'));
        $sqlCli = "SELECT pp.propriedade_id, c.id, p.nome as nome_completo, p.cpf_cnpj, 
                          COALESCE(pp.proporcao, 100) as percentual_participacao
                   FROM propriedade_proprietarios pp
                   JOIN clientes c ON pp.cliente_id = c.id
                   JOIN pessoas p ON c.pessoa_id = p.id
                   WHERE pp.propriedade_id IN ({$inClause})
                   ORDER BY pp.id ASC";
        $stCli = $pdo->prepare($sqlCli);
        $stCli->execute($pIds);
        $allCli = $stCli->fetchAll();

        $clientesPorProp = [];
        foreach ($allCli as $cliRow) {
            $pid = (int)$cliRow['propriedade_id'];
            $cid = (int)$cliRow['id'];
            if (!isset($clientesPorProp[$pid])) {
                $clientesPorProp[$pid] = [];
            }
            $jaExiste = false;
            foreach ($clientesPorProp[$pid] as &$itemExistente) {
                if ($itemExistente['id'] === $cid) {
                    $itemExistente['percentual_participacao'] = (float)$cliRow['percentual_participacao'];
                    $jaExiste = true;
                    break;
                }
            }
            if (!$jaExiste) {
                $clientesPorProp[$pid][] = [
                    'id' => $cid,
                    'nome_completo' => $cliRow['nome_completo'] ?? '',
                    'cpf_cnpj' => $cliRow['cpf_cnpj'] ?? '',
                    'percentual_participacao' => (float)$cliRow['percentual_participacao']
                ];
            }
        }

        foreach ($propriedades as &$prop) {
            $pid = (int)$prop['id'];
            $cliList = $clientesPorProp[$pid] ?? [];
            $prop['clientes'] = $cliList;
            $prop['total_proprietarios'] = count($cliList);
            $totalPart = 0.0;
            foreach ($cliList as $cl) {
                $totalPart += (float)($cl['percentual_participacao'] ?? 0);
            }
            $prop['total_participacao'] = round($totalPart, 2);
            $prop['composicao_completa'] = abs(round($totalPart, 4) - 100.0) <= 0.01;
        }
        unset($prop);

        jsonResponse($propriedades);
    }

    // POST /propriedades
    if ($method === 'POST' && !$propId) {
        $input = getJsonInput();
        $nome = trim($input['nome'] ?? ($input['nome_propriedade'] ?? ''));
        if (empty($nome)) jsonResponse(['error' => 'Nome do imóvel é obrigatório.'], 400);
        $mun = trim((string)($input['municipio'] ?? ''));
        $uf = strtoupper(trim((string)($input['uf'] ?? 'SP')));
        $cnsRi = ggValidarNormalizarCns($input['cns_ri'] ?? null);
        $oficioRi = trim((string)($input['oficio_ri'] ?? '')) ?: null;
        if ($cnsRi !== null && $mun !== '' && strlen($uf) === 2) {
            [$cnsRi, $ofFinal] = ggVincularRiMunicipio($pdo, $mun, $uf, $cnsRi, $oficioRi);
            $oficioRi = $ofFinal !== '' ? $ofFinal : $oficioRi;
        }

        $stmt = $pdo->prepare("INSERT INTO propriedades (nome, nome_propriedade, codigo_car, codigo_ccir, municipio, comarca, uf, cns_ri, oficio_ri, area_total_ha) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)");
        $stmt->execute([
            $nome,
            $nome,
            trim((string)($input['codigo_car'] ?? '')) ?: null,
            trim((string)($input['codigo_ccir'] ?? '')) ?: null,
            $mun ?: null,
            $input['comarca'] ?? null,
            $uf ?: 'SP',
            $cnsRi,
            $oficioRi,
            (float)($input['area_total_ha'] ?? 0)
        ]);
        $newPropId = (int)$pdo->lastInsertId();
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['id' => $newPropId, 'message' => 'Propriedade criada com sucesso!'], 201);
    }

    // PUT /propriedades/{id}
    if ($method === 'PUT' && $propId) {
        $input = getJsonInput();
        $stAtual = $pdo->prepare("SELECT * FROM propriedades WHERE id = ? LIMIT 1");
        $stAtual->execute([$propId]);
        $atual = $stAtual->fetch();
        if (!$atual) jsonResponse(['error' => 'Propriedade não localizada.'], 404);

        $nome = array_key_exists('nome', $input) || array_key_exists('nome_propriedade', $input)
            ? trim((string)($input['nome'] ?? ($input['nome_propriedade'] ?? '')))
            : $atual['nome_propriedade'];
        $car = array_key_exists('codigo_car', $input) ? (trim((string)$input['codigo_car']) ?: null) : $atual['codigo_car'];
        $ccir = array_key_exists('codigo_ccir', $input) ? (trim((string)$input['codigo_ccir']) ?: null) : $atual['codigo_ccir'];
        $mun = array_key_exists('municipio', $input) ? trim((string)$input['municipio']) : $atual['municipio'];
        $comarca = array_key_exists('comarca', $input) ? ($input['comarca'] ?: null) : $atual['comarca'];
        $uf = array_key_exists('uf', $input) ? strtoupper(trim((string)$input['uf'])) : $atual['uf'];
        $cnsRi = array_key_exists('cns_ri', $input) ? ggValidarNormalizarCns($input['cns_ri']) : ($atual['cns_ri'] ?? null);
        $oficioRi = array_key_exists('oficio_ri', $input) ? (trim((string)$input['oficio_ri']) ?: null) : ($atual['oficio_ri'] ?? null);
        $areaTotal = array_key_exists('area_total_ha', $input) ? (float)$input['area_total_ha'] : (float)($atual['area_total_ha'] ?? 0);

        if ($cnsRi !== null && !empty($mun) && strlen((string)$uf) === 2) {
            [$cnsRi, $ofFinal] = ggVincularRiMunicipio($pdo, (string)$mun, (string)$uf, $cnsRi, $oficioRi);
            if ($ofFinal !== '' && empty($oficioRi)) $oficioRi = $ofFinal;
        }

        $stmt = $pdo->prepare("UPDATE propriedades SET nome = ?, nome_propriedade = ?, codigo_car = ?, codigo_ccir = ?, municipio = ?, comarca = ?, uf = ?, cns_ri = ?, oficio_ri = ?, area_total_ha = ? WHERE id = ?");
        $stmt->execute([
            $nome,
            $nome,
            $car,
            $ccir,
            $mun,
            $comarca,
            $uf,
            $cnsRi,
            $oficioRi,
            $areaTotal,
            $propId
        ]);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['id' => $propId, 'message' => 'Propriedade atualizada com sucesso!']);
    }

    // DELETE /propriedades/{id}
    if ($method === 'DELETE' && $propId && !$subResource) {
        $stLev = $pdo->prepare("SELECT COUNT(*) FROM levantamentos WHERE propriedade_id = ?");
        $stLev->execute([(int)$propId]);
        if ((int)$stLev->fetchColumn() > 0) {
            jsonResponse(['error' => 'Não é possível excluir: existem levantamentos vinculados a esta propriedade.'], 409);
        }
        excluirComLapide($pdo, 'propriedades', (int)$propId);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Propriedade excluída com sucesso!']);
    }
}

function ggPareceCodigoSigef(?string $valor): bool {
    if ($valor === null) return false;
    $limpo = trim($valor);
    return $limpo !== '' && strlen($limpo) <= 64 && strpos($limpo, ' ') === false;
}

function ggSincronizarSigefNoDesenho(PDO $pdo, ?int $desenhoId, ?string $codigoSigef = null, ?int $excluirMatriculaId = null, bool $apenasVazias = false): void {
    if (!$desenhoId) return;
    $codigoAlvo = ($codigoSigef !== null && trim($codigoSigef) !== '') ? trim($codigoSigef) : null;
    if ($codigoAlvo === null) {
        $st = $pdo->prepare("SELECT DISTINCT TRIM(georreferenciamento) AS cod FROM matriculas WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''");
        $st->execute([$desenhoId]);
        $codigos = array_values(array_filter(array_map(fn($r) => (string)$r['cod'], $st->fetchAll()), fn($c) => ggPareceCodigoSigef($c)));
        if (count($codigos) !== 1) return;
        $codigoAlvo = $codigos[0];
        $apenasVazias = true;
    } elseif (!ggPareceCodigoSigef($codigoAlvo)) {
        return;
    }

    $sql = "UPDATE matriculas SET georreferenciamento = ? WHERE desenho_id = ?";
    $params = [$codigoAlvo, $desenhoId];
    if ($excluirMatriculaId !== null) {
        $sql .= " AND id != ?";
        $params[] = $excluirMatriculaId;
    }
    if ($apenasVazias) {
        $sql .= " AND (georreferenciamento IS NULL OR TRIM(georreferenciamento) = '')";
    } else {
        $sql .= " AND COALESCE(TRIM(georreferenciamento), '') != ?";
        $params[] = $codigoAlvo;
    }
    $pdo->prepare($sql)->execute($params);
    $pdo->prepare("UPDATE desenhos SET codigo_sigef = ? WHERE id = ?")->execute([$codigoAlvo, $desenhoId]);
}

function ggSincronizarAreaSigefNoDesenho(PDO $pdo, ?int $desenhoId, ?float $areaSigefHa = null, ?int $excluirMatriculaId = null, bool $apenasVazias = true): void {
    if (!$desenhoId) return;
    $stCod = $pdo->prepare("SELECT DISTINCT TRIM(georreferenciamento) AS cod FROM matriculas WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''");
    $stCod->execute([$desenhoId]);
    $codigos = array_values(array_filter(array_map(fn($r) => (string)$r['cod'], $stCod->fetchAll()), fn($c) => ggPareceCodigoSigef($c)));
    if (count($codigos) > 1) return;

    $areaAlvo = ($areaSigefHa !== null && $areaSigefHa > 0) ? round($areaSigefHa, 4) : null;
    if ($areaAlvo === null) {
        $stAreas = $pdo->prepare("SELECT area_sigef_ha FROM matriculas WHERE desenho_id = ? AND area_sigef_ha IS NOT NULL AND area_sigef_ha > 0");
        $stAreas->execute([$desenhoId]);
        $distintos = [];
        foreach ($stAreas->fetchAll() as $row) {
            $v = round((float)$row['area_sigef_ha'], 4);
            $jaExiste = false;
            foreach ($distintos as $d) {
                if (abs($v - $d) < 1e-4) { $jaExiste = true; break; }
            }
            if (!$jaExiste) $distintos[] = $v;
        }
        if (count($distintos) !== 1) return;
        $areaAlvo = $distintos[0];
        $apenasVazias = true;
    }

    $sql = "UPDATE matriculas SET area_sigef_ha = ? WHERE desenho_id = ?";
    $params = [$areaAlvo, $desenhoId];
    if ($excluirMatriculaId !== null) {
        $sql .= " AND id != ?";
        $params[] = $excluirMatriculaId;
    }
    if ($apenasVazias) {
        $sql .= " AND (area_sigef_ha IS NULL OR area_sigef_ha <= 0)";
    } else {
        $sql .= " AND (area_sigef_ha IS NULL OR ABS(area_sigef_ha - ?) >= 0.0001)";
        $params[] = $areaAlvo;
    }
    $pdo->prepare($sql)->execute($params);
    $pdo->prepare("UPDATE desenhos SET area_sigef_ha = ? WHERE id = ?")->execute([$areaAlvo, $desenhoId]);
}

// Helpers de armazenamento seguro de arquivos de matrículas na nuvem
function ggMatriculasBaseDir(): string {
    $acima = dirname(__DIR__) . '/uploads_nuvem/matriculas';
    $dentro = __DIR__ . '/uploads_nuvem/matriculas';
    if (@is_dir($acima) || @mkdir($acima, 0755, true)) {
        if (@is_writable($acima)) return $acima;
    }
    if (!@is_dir($dentro)) {
        @mkdir($dentro, 0755, true);
    }
    $htaccess = dirname($dentro) . '/.htaccess';
    if (!file_exists($htaccess)) {
        @file_put_contents($htaccess, "Order allow,deny\nDeny from all\n");
    }
    return $dentro;
}

function ggMatriculasUploadDir(int $matId): string {
    $dir = ggMatriculasBaseDir() . '/' . $matId;
    if (!@is_dir($dir)) {
        @mkdir($dir, 0755, true);
    }
    return $dir;
}

function ggResolverArquivoMatriculaNuvem(int $matId, string $slot): ?string {
    $dir = ggMatriculasBaseDir() . '/' . $matId;
    if (!is_dir($dir)) return null;
    $prefixos = [
        'original' => "Matricula_{$matId}_Certidao_Original.",
        'limpo' => "Matricula_{$matId}_Certidao_Sem_Marca.",
        'memorial' => "Matricula_{$matId}_Memorial_SIGEF.",
        'mapa' => "Matricula_{$matId}_Mapa_SIGEF.",
    ];
    $pref = $prefixos[$slot] ?? null;
    if (!$pref) return null;
    foreach (@scandir($dir) ?: [] as $f) {
        if ($f === '.' || $f === '..') continue;
        if (str_starts_with($f, $pref) && is_file($dir . '/' . $f)) {
            return $dir . '/' . $f;
        }
    }
    return null;
}

function ggServirArquivoMatricula(string $caminho, bool $download = false): void {
    if (!is_file($caminho)) {
        jsonResponse(['error' => 'Arquivo não encontrado no servidor.'], 404);
    }
    $ext = strtolower(pathinfo($caminho, PATHINFO_EXTENSION));
    $mimes = [
        'pdf' => 'application/pdf',
        'png' => 'image/png',
        'jpg' => 'image/jpeg',
        'jpeg' => 'image/jpeg',
        'webp' => 'image/webp',
        'tif' => 'image/tiff',
        'tiff' => 'image/tiff',
    ];
    $mime = $mimes[$ext] ?? 'application/octet-stream';
    $disp = $download ? 'attachment' : 'inline';
    $nome = basename($caminho);
    header('Content-Type: ' . $mime);
    header('Content-Length: ' . filesize($caminho));
    header('Content-Disposition: ' . $disp . '; filename="' . $nome . '"');
    readfile($caminho);
    exit;
}

// 3. ROTAS DE MATRÍCULAS
if ($method === 'GET' && $route === '/matriculas') {
    $stmt = $pdo->query("
        SELECT m.*,
               COALESCE(NULLIF(m.numero_matricula, ''), m.numero) AS numero_matricula,
               p.nome_propriedade,
               p.codigo_ccir AS propriedade_ccir,
               p.codigo_car AS propriedade_car,
               p.municipio AS propriedade_municipio,
               p.uf AS propriedade_uf,
               (
                   SELECT lm.levantamento_id
                   FROM levantamento_matriculas lm
                   WHERE lm.matricula_id = m.id
                   ORDER BY lm.id DESC
                   LIMIT 1
               ) AS levantamento_id
        FROM matriculas m
        LEFT JOIN propriedades p ON m.propriedade_id = p.id
        ORDER BY m.id DESC
    ");
    $rows = $stmt->fetchAll();

    // Carrega proprietários vinculados às propriedades em uma consulta única
    $propIds = array_values(array_unique(array_filter(array_map(fn($r) => (int)($r['propriedade_id'] ?? 0), $rows))));
    $propsMap = [];
    if (!empty($propIds)) {
        $in = implode(',', $propIds);
        foreach (['propriedade_clientes', 'propriedade_proprietarios'] as $tblProp) {
            try {
                $stProp = $pdo->query("
                    SELECT pc.propriedade_id, COALESCE(pe.nome, c.nome) AS nome_cliente
                    FROM {$tblProp} pc
                    JOIN clientes c ON pc.cliente_id = c.id
                    LEFT JOIN pessoas pe ON c.pessoa_id = pe.id
                    WHERE pc.propriedade_id IN ({$in})
                ");
                foreach ($stProp->fetchAll() as $pr) {
                    $pid = (int)$pr['propriedade_id'];
                    $nomeC = trim((string)($pr['nome_cliente'] ?? ''));
                    if ($nomeC !== '') {
                        $propsMap[$pid][$nomeC] = true;
                    }
                }
            } catch (Throwable $e) {}
        }
    }

    foreach ($rows as &$r) {
        $mid = (int)$r['id'];
        $pid = (int)($r['propriedade_id'] ?? 0);
        $r['proprietarios_nomes'] = isset($propsMap[$pid]) ? implode(', ', array_keys($propsMap[$pid])) : '';
        $temOrigNuvem = ggResolverArquivoMatriculaNuvem($mid, 'original') !== null;
        $temLimpoNuvem = ggResolverArquivoMatriculaNuvem($mid, 'limpo') !== null;
        $temMemNuvem = ggResolverArquivoMatriculaNuvem($mid, 'memorial') !== null;
        $temMapaNuvem = ggResolverArquivoMatriculaNuvem($mid, 'mapa') !== null;
        $r['tem_pdf'] = $temOrigNuvem || !empty($r['caminho_arquivo_pdf']) || !empty($r['caminho_pdf']);
        $r['tem_pdf_limpo'] = $temLimpoNuvem || !empty($r['caminho_arquivo_pdf_limpo']);
        $r['tem_memorial_sigef'] = $temMemNuvem || !empty($r['caminho_arquivo_memorial_sigef']);
        $r['tem_mapa_sigef'] = $temMapaNuvem || !empty($r['caminho_arquivo_mapa_sigef']);
        $r['tem_pdf_nuvem'] = $temOrigNuvem;
        $r['tem_pdf_limpo_nuvem'] = $temLimpoNuvem;
        $r['tem_memorial_nuvem'] = $temMemNuvem;
        $r['tem_mapa_nuvem'] = $temMapaNuvem;
    }
    unset($r);
    jsonResponse($rows);
}

if ($method === 'GET' && $route === '/matriculas/arquivos-status') {
    $baseDir = ggMatriculasBaseDir();
    $status = [];
    if (is_dir($baseDir)) {
        foreach (@scandir($baseDir) ?: [] as $sub) {
            if (!ctype_digit($sub)) continue;
            $mid = (int)$sub;
            $item = [];
            foreach (['original', 'limpo', 'memorial', 'mapa'] as $slot) {
                $arq = ggResolverArquivoMatriculaNuvem($mid, $slot);
                if ($arq !== null) {
                    $item[$slot] = [
                        'exists' => true,
                        'size' => filesize($arq),
                        'ext' => '.' . strtolower(pathinfo($arq, PATHINFO_EXTENSION)),
                        'filename' => basename($arq),
                    ];
                }
            }
            if (!empty($item)) {
                $status[(string)$mid] = $item;
            }
        }
    }
    jsonResponse(['arquivos' => $status]);
}

if (preg_match('#^/matriculas/([0-9]+)/sigef/(memorial|mapa)$#', $route, $matches)) {
    $matId = (int)$matches[1];
    $tipo = strtolower($matches[2]);
    $col = $tipo === 'memorial' ? 'caminho_arquivo_memorial_sigef' : 'caminho_arquivo_mapa_sigef';
    $sufixo = $tipo === 'memorial' ? 'Memorial_SIGEF' : 'Mapa_SIGEF';

    if ($method === 'POST') {
        if (empty($_FILES['file']) || $_FILES['file']['error'] !== UPLOAD_ERR_OK) {
            jsonResponse(['error' => 'Arquivo não recebido ou inválido.'], 400);
        }
        $ext = strtolower(pathinfo($_FILES['file']['name'] ?? '', PATHINFO_EXTENSION) ?: 'pdf');
        if (!in_array($ext, ['pdf', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff'], true)) {
            jsonResponse(['error' => 'Formato inválido.'], 400);
        }
        $dir = ggMatriculasUploadDir($matId);
        // Remove versão anterior do mesmo slot se existir com outra extensão
        $antigo = ggResolverArquivoMatriculaNuvem($matId, $tipo);
        if ($antigo && is_file($antigo)) @unlink($antigo);
        $dest = $dir . "/Matricula_{$matId}_{$sufixo}.{$ext}";
        if (!move_uploaded_file($_FILES['file']['tmp_name'], $dest)) {
            jsonResponse(['error' => 'Falha ao salvar arquivo no servidor.'], 500);
        }
        $pdo->prepare("UPDATE matriculas SET {$col} = COALESCE(NULLIF({$col}, ''), ?) WHERE id = ?")->execute([basename($dest), $matId]);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['sucesso' => true, 'tipo' => $tipo, 'filename' => basename($dest), 'size' => filesize($dest)]);
    }

    if ($method === 'GET') {
        $arq = ggResolverArquivoMatriculaNuvem($matId, $tipo);
        if (!$arq) {
            jsonResponse(['error' => 'Documento SIGEF ainda não sincronizado na nuvem para esta matrícula.'], 404);
        }
        ggServirArquivoMatricula($arq, !empty($_GET['download']));
    }
}

if (preg_match('#^/matriculas/([0-9]+)(?:/([a-zA-Z0-9_-]+))?$#', $route, $matches)) {
    $matId = (int)$matches[1];
    $action = isset($matches[2]) ? $matches[2] : null;

    if ($method === 'POST' && $action === 'upload-pdf') {
        if (empty($_FILES['file']) || $_FILES['file']['error'] !== UPLOAD_ERR_OK) {
            jsonResponse(['error' => 'Arquivo não recebido ou inválido.'], 400);
        }
        $versaoRaw = strtolower(trim((string)($_POST['versao'] ?? $_GET['versao'] ?? 'original')));
        $slot = in_array($versaoRaw, ['limpo', 'sem_marca', 'sem-marca'], true) ? 'limpo' : 'original';
        $ext = strtolower(pathinfo($_FILES['file']['name'] ?? '', PATHINFO_EXTENSION) ?: 'pdf');
        if (!in_array($ext, ['pdf', 'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff'], true)) {
            jsonResponse(['error' => 'Formato inválido.'], 400);
        }
        $dir = ggMatriculasUploadDir($matId);
        $antigo = ggResolverArquivoMatriculaNuvem($matId, $slot);
        if ($antigo && is_file($antigo)) @unlink($antigo);
        $nomeDest = $slot === 'limpo' ? "Matricula_{$matId}_Certidao_Sem_Marca.{$ext}" : "Matricula_{$matId}_Certidao_Original.{$ext}";
        $dest = $dir . '/' . $nomeDest;
        if (!move_uploaded_file($_FILES['file']['tmp_name'], $dest)) {
            jsonResponse(['error' => 'Falha ao salvar arquivo no servidor.'], 500);
        }
        $col = $slot === 'limpo' ? 'caminho_arquivo_pdf_limpo' : 'caminho_arquivo_pdf';
        $pdo->prepare("UPDATE matriculas SET {$col} = COALESCE(NULLIF({$col}, ''), ?) WHERE id = ?")->execute([$nomeDest, $matId]);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['sucesso' => true, 'versao' => $slot, 'filename' => $nomeDest, 'size' => filesize($dest), 'message' => 'Arquivo anexado na nuvem com sucesso!']);
    }

    if ($method === 'GET' && $action === 'download-pdf') {
        $versaoRaw = strtolower(trim((string)($_GET['versao'] ?? 'original')));
        $slot = in_array($versaoRaw, ['limpo', 'sem_marca', 'sem-marca'], true) ? 'limpo' : 'original';
        $arq = ggResolverArquivoMatriculaNuvem($matId, $slot);
        if (!$arq) {
            jsonResponse(['error' => $slot === 'limpo' ? 'PDF sem marca d\'água ainda não sincronizado na nuvem.' : 'PDF da matrícula ainda não sincronizado na nuvem.'], 404);
        }
        ggServirArquivoMatricula($arq, !empty($_GET['download']));
    }

    if ($method === 'GET' && $action === 'historico') {
        $stmt = $pdo->prepare("SELECT * FROM matricula_historico WHERE matricula_id = ? ORDER BY data_ato DESC, id DESC");
        $stmt->execute([$matId]);
        jsonResponse($stmt->fetchAll());
    }

    if ($method === 'PUT' && !$action) {
        $input = getJsonInput();
        $stAtualMat = $pdo->prepare("SELECT propriedade_id, desenho_id, georreferenciamento FROM matriculas WHERE id = ?");
        $stAtualMat->execute([$matId]);
        $atualMat = $stAtualMat->fetch();
        $desenhoAntes = ($atualMat && !empty($atualMat['desenho_id'])) ? (int)$atualMat['desenho_id'] : null;

        $temNum = array_key_exists('numero', $input) || array_key_exists('numero_matricula', $input);
        $num = $input['numero'] ?? ($input['numero_matricula'] ?? null);
        $temLivro = array_key_exists('livro', $input) || array_key_exists('livro_registro', $input);
        $livroVal = $input['livro'] ?? ($input['livro_registro'] ?? null);
        $temFolha = array_key_exists('folha', $input) || array_key_exists('folha_registro', $input);
        $folhaVal = $input['folha'] ?? ($input['folha_registro'] ?? null);
        $temCartorio = array_key_exists('cartorio', $input) || array_key_exists('cri_comarca', $input);
        $cartorioVal = $input['cartorio'] ?? ($input['cri_comarca'] ?? null);
        $temCriComarca = array_key_exists('cri_comarca', $input);
        $temCriCirc = array_key_exists('cri_circunscricao', $input);
        $temLivroReg = array_key_exists('livro_registro', $input) || array_key_exists('livro', $input);
        $livroRegVal = $input['livro_registro'] ?? ($input['livro'] ?? null);
        $temFolhaReg = array_key_exists('folha_registro', $input) || array_key_exists('folha', $input);
        $folhaRegVal = $input['folha_registro'] ?? ($input['folha'] ?? null);
        $temCnm = array_key_exists('cnm', $input);
        $temMunLoc = array_key_exists('municipio_localizacao', $input);
        $temUfLoc = array_key_exists('uf_localizacao', $input);
        $temDataAbertura = array_key_exists('data_abertura', $input);
        $temDataEmissao = array_key_exists('data_emissao_certidao', $input);
        $temAreaHa = array_key_exists('area_ha', $input) || array_key_exists('area_registrada_ha', $input);
        $areaHaRaw = $input['area_ha'] ?? ($input['area_registrada_ha'] ?? null);
        $areaHaVal = ($areaHaRaw !== null && $areaHaRaw !== '') ? (float)$areaHaRaw : null;
        $temAreaSigef = array_key_exists('area_sigef_ha', $input);
        $areaSigefRaw = $temAreaSigef && $input['area_sigef_ha'] !== null && $input['area_sigef_ha'] !== '' ? (float)$input['area_sigef_ha'] : null;
        $areaSigefVal = ($areaSigefRaw !== null && $areaSigefRaw > 0) ? round($areaSigefRaw, 4) : null;
        $temPerimetro = array_key_exists('perimetro_m', $input);
        $perimetroVal = ($temPerimetro && $input['perimetro_m'] !== null && $input['perimetro_m'] !== '') ? (float)$input['perimetro_m'] : null;
        $temCcir = array_key_exists('ccir', $input) || array_key_exists('codigo_ccir', $input);
        $ccirVal = $input['ccir'] ?? ($input['codigo_ccir'] ?? null);
        $temItr = array_key_exists('itr', $input) || array_key_exists('codigo_itr', $input);
        $itrVal = $input['itr'] ?? ($input['codigo_itr'] ?? null);
        $temValorItr = array_key_exists('valor_itr', $input);
        $valorItr = ($temValorItr && $input['valor_itr'] !== null && $input['valor_itr'] !== '') ? (float)$input['valor_itr'] : null;
        $temDenom = array_key_exists('denominacao', $input) || array_key_exists('denominacao_gleba', $input);
        $denomVal = $input['denominacao'] ?? ($input['denominacao_gleba'] ?? null);
        $temGeorref = array_key_exists('georreferenciamento', $input);
        $georrefVal = $temGeorref && $input['georreferenciamento'] !== null && trim((string)$input['georreferenciamento']) !== '' ? trim((string)$input['georreferenciamento']) : null;
        $temDesenhoId = array_key_exists('desenho_id', $input);
        $desenhoIdVal = $temDesenhoId && $input['desenho_id'] !== null && $input['desenho_id'] !== '' ? (int)$input['desenho_id'] : null;
        if ($temDesenhoId && $desenhoIdVal === null) {
            if ($atualMat) {
                $pdo->prepare("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)")->execute([(int)$atualMat['propriedade_id']]);
                $desenhoIdVal = (int)$pdo->lastInsertId();
            }
        }
        $stmt = $pdo->prepare("UPDATE matriculas SET
            numero = CASE WHEN ? THEN ? ELSE numero END,
            numero_matricula = CASE WHEN ? THEN ? ELSE numero_matricula END,
            livro = CASE WHEN ? THEN ? ELSE livro END,
            folha = CASE WHEN ? THEN ? ELSE folha END,
            cartorio = CASE WHEN ? THEN ? ELSE cartorio END,
            cri_comarca = CASE WHEN ? THEN ? ELSE cri_comarca END,
            cri_circunscricao = CASE WHEN ? THEN ? ELSE cri_circunscricao END,
            livro_registro = CASE WHEN ? THEN ? ELSE livro_registro END,
            folha_registro = CASE WHEN ? THEN ? ELSE folha_registro END,
            cnm = CASE WHEN ? THEN ? ELSE cnm END,
            municipio_localizacao = CASE WHEN ? THEN ? ELSE municipio_localizacao END,
            uf_localizacao = CASE WHEN ? THEN ? ELSE uf_localizacao END,
            data_abertura = CASE WHEN ? THEN ? ELSE data_abertura END,
            data_emissao_certidao = CASE WHEN ? THEN ? ELSE data_emissao_certidao END,
            area_ha = CASE WHEN ? THEN ? ELSE area_ha END,
            area_sigef_ha = CASE WHEN ? THEN ? ELSE area_sigef_ha END,
            perimetro_m = CASE WHEN ? THEN ? ELSE perimetro_m END,
            ccir = CASE WHEN ? THEN ? ELSE ccir END,
            itr = CASE WHEN ? THEN ? ELSE itr END,
            valor_itr = CASE WHEN ? THEN ? ELSE valor_itr END,
            denominacao = CASE WHEN ? THEN ? ELSE denominacao END,
            georreferenciamento = CASE WHEN ? THEN ? ELSE georreferenciamento END,
            desenho_id = CASE WHEN ? THEN ? ELSE desenho_id END,
            matricula_origem_desenho_id = NULL
            WHERE id = ?");
        $stmt->execute([
            $temNum ? 1 : 0, $num,
            $temNum ? 1 : 0, $num,
            $temLivro ? 1 : 0, $livroVal,
            $temFolha ? 1 : 0, $folhaVal,
            $temCartorio ? 1 : 0, $cartorioVal,
            $temCriComarca ? 1 : 0, $input['cri_comarca'] ?? null,
            $temCriCirc ? 1 : 0, $input['cri_circunscricao'] ?? null,
            $temLivroReg ? 1 : 0, $livroRegVal,
            $temFolhaReg ? 1 : 0, $folhaRegVal,
            $temCnm ? 1 : 0, $input['cnm'] ?? null,
            $temMunLoc ? 1 : 0, $input['municipio_localizacao'] ?? null,
            $temUfLoc ? 1 : 0, $input['uf_localizacao'] ?? null,
            $temDataAbertura ? 1 : 0, $input['data_abertura'] ?? null,
            $temDataEmissao ? 1 : 0, $input['data_emissao_certidao'] ?? null,
            $temAreaHa ? 1 : 0, $areaHaVal,
            $temAreaSigef ? 1 : 0, $areaSigefVal,
            $temPerimetro ? 1 : 0, $perimetroVal,
            $temCcir ? 1 : 0, $ccirVal,
            $temItr ? 1 : 0, $itrVal,
            $temValorItr ? 1 : 0, $valorItr,
            $temDenom ? 1 : 0, $denomVal,
            $temGeorref ? 1 : 0, $georrefVal,
            $temDesenhoId ? 1 : 0, $desenhoIdVal,
            $matId
        ]);
        $desenhoFinal = $temDesenhoId ? $desenhoIdVal : $desenhoAntes;
        if ($desenhoFinal !== null) {
            if ($temGeorref && ggPareceCodigoSigef($georrefVal)) {
                ggSincronizarSigefNoDesenho($pdo, $desenhoFinal, $georrefVal, $matId, false);
            } elseif ($temDesenhoId && $desenhoFinal !== $desenhoAntes && ($temGeorref ? $georrefVal === null : trim((string)($atualMat['georreferenciamento'] ?? '')) === '')) {
                ggSincronizarSigefNoDesenho($pdo, $desenhoFinal, null, null, true);
            }
            if ($temAreaSigef && $areaSigefVal !== null) {
                ggSincronizarAreaSigefNoDesenho($pdo, $desenhoFinal, $areaSigefVal, $matId, false);
            } elseif ($temDesenhoId && $desenhoFinal !== $desenhoAntes && (!$temAreaSigef || $areaSigefVal === null)) {
                ggSincronizarAreaSigefNoDesenho($pdo, $desenhoFinal, null, null, true);
            }
        }
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['id' => $matId, 'message' => 'Matrícula atualizada!']);
    }

    if ($method === 'POST' && $action === 'desvincular-desenho') {
        $stMat = $pdo->prepare("SELECT propriedade_id, desenho_id FROM matriculas WHERE id = ?");
        $stMat->execute([$matId]);
        $mRow = $stMat->fetch();
        if (!$mRow) jsonResponse(['error' => 'Matrícula não encontrada.'], 404);
        $propIdMat = (int)$mRow['propriedade_id'];
        $desAtual = $mRow['desenho_id'] ? (int)$mRow['desenho_id'] : null;
        if ($desAtual) {
            $stQtd = $pdo->prepare("SELECT COUNT(*) FROM matriculas WHERE desenho_id = ?");
            $stQtd->execute([$desAtual]);
            if ((int)$stQtd->fetchColumn() <= 1) {
                jsonResponse(['sucesso' => true, 'matricula_id' => $matId, 'desenho_id' => $desAtual, 'ja_individual' => true]);
            }
        }
        $pdo->prepare("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)")->execute([$propIdMat]);
        $novoDes = (int)$pdo->lastInsertId();
        $pdo->prepare("UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id = ?")->execute([$novoDes, $matId]);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['sucesso' => true, 'matricula_id' => $matId, 'desenho_id' => $novoDes, 'ja_individual' => false]);
    }

    if ($method === 'DELETE' && !$action) {
        $stInfo = $pdo->prepare("SELECT propriedade_id, desenho_id FROM matriculas WHERE id = ?");
        $stInfo->execute([(int)$matId]);
        $mInfo = $stInfo->fetch();
        if (!$mInfo) jsonResponse(['error' => 'Matrícula não encontrada.'], 404);
        $desId = !empty($mInfo['desenho_id']) ? (int)$mInfo['desenho_id'] : null;

        $outras = [];
        if ($desId !== null) {
            $stOut = $pdo->prepare("SELECT id FROM matriculas WHERE desenho_id = ? AND id != ? ORDER BY id ASC");
            $stOut->execute([$desId, (int)$matId]);
            $outras = $stOut->fetchAll(PDO::FETCH_COLUMN);
        }

        if (!empty($outras)) {
            $substituta = (int)$outras[0];
            $pdo->prepare("UPDATE pontos SET matricula_id = ? WHERE matricula_id = ? AND desenho_id = ?")->execute([$substituta, (int)$matId, $desId]);
            $pdo->prepare("UPDATE segmentos SET matricula_id = ? WHERE matricula_id = ? AND desenho_id = ?")->execute([$substituta, (int)$matId, $desId]);
            $pdo->prepare("UPDATE banco_pontos SET matricula_id = ? WHERE matricula_id = ? AND desenho_id = ?")->execute([$substituta, (int)$matId, $desId]);
            excluirComLapide($pdo, 'matriculas', (int)$matId);
            touchCloudSyncTimestamp($pdo);
            jsonResponse(['message' => 'Matrícula excluída com sucesso!']);
        }

        if ($desId !== null) {
            $stPt = $pdo->prepare("SELECT COUNT(*) FROM pontos WHERE desenho_id = ? OR matricula_id = ?");
            $stPt->execute([$desId, (int)$matId]);
            $stSeg = $pdo->prepare("SELECT COUNT(*) FROM segmentos WHERE desenho_id = ? OR matricula_id = ?");
            $stSeg->execute([$desId, (int)$matId]);
            $stBp = $pdo->prepare("SELECT COUNT(*) FROM banco_pontos WHERE desenho_id = ? OR matricula_id = ?");
            $stBp->execute([$desId, (int)$matId]);
        } else {
            $stPt = $pdo->prepare("SELECT COUNT(*) FROM pontos WHERE matricula_id = ?");
            $stPt->execute([(int)$matId]);
            $stSeg = $pdo->prepare("SELECT COUNT(*) FROM segmentos WHERE matricula_id = ?");
            $stSeg->execute([(int)$matId]);
            $stBp = $pdo->prepare("SELECT COUNT(*) FROM banco_pontos WHERE matricula_id = ?");
            $stBp->execute([(int)$matId]);
        }
        if ((int)$stPt->fetchColumn() > 0 || (int)$stSeg->fetchColumn() > 0 || (int)$stBp->fetchColumn() > 0) {
            jsonResponse(['error' => 'Não é possível excluir a matrícula pois existem pontos, segmentos ou pontos homologados vinculados.'], 409);
        }
        excluirComLapide($pdo, 'matriculas', (int)$matId);
        if ($desId !== null) {
            $stRest = $pdo->prepare("SELECT COUNT(*) FROM matriculas WHERE desenho_id = ?");
            $stRest->execute([$desId]);
            if ((int)$stRest->fetchColumn() === 0) {
                excluirComLapide($pdo, 'desenhos', $desId);
            }
        }
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Matrícula excluída com sucesso!']);
    }
}

// 3b. ROTAS DE DESENHOS (ligação simétrica na nuvem)
if ($route === '/desenhos/vincular' && $method === 'POST') {
    $input = getJsonInput();
    $rawIds = $input['matricula_ids'] ?? [];
    $ids = array_values(array_unique(array_filter(array_map('intval', is_array($rawIds) ? $rawIds : []), fn($v) => $v > 0)));
    if (empty($ids)) jsonResponse(['error' => 'Informe ao menos uma matrícula.'], 400);
    $ph = implode(',', array_fill(0, count($ids), '?'));
    $stM = $pdo->prepare("SELECT id, propriedade_id, desenho_id FROM matriculas WHERE id IN ({$ph})");
    $stM->execute($ids);
    $rowsM = $stM->fetchAll();
    if (count($rowsM) !== count($ids)) jsonResponse(['error' => 'Uma ou mais matrículas não encontradas.'], 404);
    $props = array_unique(array_map(fn($r) => (int)$r['propriedade_id'], $rowsM));
    if (count($props) > 1) jsonResponse(['error' => 'As matrículas devem pertencer à mesma propriedade.'], 400);
    $propAlvo = $props[0];

    $desTarget = isset($input['desenho_id']) && $input['desenho_id'] !== '' ? (int)$input['desenho_id'] : null;
    if ($desTarget === null) {
        // Escolhe o primeiro desenho que já tenha dados ou cria um novo
        foreach ($rowsM as $rm) {
            if (!empty($rm['desenho_id'])) {
                $did = (int)$rm['desenho_id'];
                $stC = $pdo->prepare("SELECT (SELECT COUNT(*) FROM pontos WHERE desenho_id=?) + (SELECT COUNT(*) FROM segmentos WHERE desenho_id=?) + (SELECT COUNT(*) FROM banco_pontos WHERE desenho_id=?)");
                $stC->execute([$did, $did, $did]);
                if ((int)$stC->fetchColumn() > 0) { $desTarget = $did; break; }
                if ($desTarget === null) $desTarget = $did;
            }
        }
        if ($desTarget === null) {
            $pdo->prepare("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)")->execute([$propAlvo]);
            $desTarget = (int)$pdo->lastInsertId();
        }
    }
    $pdo->prepare("UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id IN ({$ph})")->execute(array_merge([$desTarget], $ids));
    if (array_key_exists('nome', $input)) {
        $nomeDes = trim((string)($input['nome'] ?? '')) ?: null;
        $pdo->prepare("UPDATE desenhos SET nome = ? WHERE id = ?")->execute([$nomeDes, $desTarget]);
    }
    ggSincronizarSigefNoDesenho($pdo, $desTarget, null, null, true);
    ggSincronizarAreaSigefNoDesenho($pdo, $desTarget, null, null, true);
    touchCloudSyncTimestamp($pdo);
    jsonResponse(['sucesso' => true, 'desenho_id' => $desTarget, 'propriedade_id' => $propAlvo]);
}
if (preg_match('#^/desenhos/([0-9]+)$#', $route, $mDes) && $method === 'PUT') {
    $did = (int)$mDes[1];
    $input = getJsonInput();
    $stDes = $pdo->prepare("SELECT id, propriedade_id, nome, codigo_sigef, area_sigef_ha FROM desenhos WHERE id = ?");
    $stDes->execute([$did]);
    $atualDes = $stDes->fetch();
    if (!$atualDes) jsonResponse(['error' => 'Desenho não encontrado.'], 404);

    $sets = [];
    $params = [];
    $nomeDes = $atualDes['nome'];
    if (array_key_exists('nome', $input)) {
        $nomeDes = trim((string)($input['nome'] ?? '')) ?: null;
        $sets[] = "nome = ?";
        $params[] = $nomeDes;
    }
    $codSigef = $atualDes['codigo_sigef'];
    if (array_key_exists('codigo_sigef', $input)) {
        $codSigef = trim((string)($input['codigo_sigef'] ?? '')) ?: null;
        $sets[] = "codigo_sigef = ?";
        $params[] = $codSigef;
    }
    $areaSigef = $atualDes['area_sigef_ha'] !== null ? (float)$atualDes['area_sigef_ha'] : null;
    if (array_key_exists('area_sigef_ha', $input)) {
        $rawA = ($input['area_sigef_ha'] !== null && $input['area_sigef_ha'] !== '') ? (float)$input['area_sigef_ha'] : null;
        $areaSigef = ($rawA !== null && $rawA > 0) ? round($rawA, 4) : null;
        $sets[] = "area_sigef_ha = ?";
        $params[] = $areaSigef;
    }
    if (!empty($sets)) {
        $params[] = $did;
        $pdo->prepare("UPDATE desenhos SET " . implode(', ', $sets) . " WHERE id = ?")->execute($params);
    }

    $stCodM = $pdo->prepare("SELECT DISTINCT TRIM(georreferenciamento) AS cod FROM matriculas WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''");
    $stCodM->execute([$did]);
    $codsM = array_values(array_filter(array_map(fn($r) => (string)$r['cod'], $stCodM->fetchAll()), fn($c) => ggPareceCodigoSigef($c)));
    if (count($codsM) <= 1) {
        if (array_key_exists('codigo_sigef', $input)) {
            $pdo->prepare("UPDATE matriculas SET georreferenciamento = ? WHERE desenho_id = ?")->execute([$codSigef, $did]);
        }
        if (array_key_exists('area_sigef_ha', $input)) {
            $pdo->prepare("UPDATE matriculas SET area_sigef_ha = ? WHERE desenho_id = ?")->execute([$areaSigef, $did]);
        }
    }
    touchCloudSyncTimestamp($pdo);
    jsonResponse(['id' => $did, 'nome' => $nomeDes, 'codigo_sigef' => $codSigef, 'area_sigef_ha' => $areaSigef]);
}

// 4. ROTAS DE LEVANTAMENTOS
if (preg_match('#^/levantamentos(?:/([0-9]+))?(?:/([a-zA-Z0-9_-]+))?$#', $route, $matches)) {
    $levId = isset($matches[1]) && $matches[1] !== '' ? (int)$matches[1] : null;
    $action = isset($matches[2]) ? $matches[2] : null;

    // GET /levantamentos/{id}/pontos
    if ($method === 'GET' && $levId && $action === 'pontos') {
        $stmt = $pdo->prepare("SELECT *, COALESCE(lat, lat_corrigido) as lat, COALESCE(lon, lon_corrigido) as lon, COALESCE(alt, altitude) as alt, COALESCE(este, e_original) as este, COALESCE(norte, n_original) as norte FROM pontos WHERE levantamento_id = ? ORDER BY ordem_caminhamento ASC, id ASC");
        $stmt->execute([$levId]);
        jsonResponse($stmt->fetchAll());
    }

    // GET /levantamentos/{id}/segmentos
    if ($method === 'GET' && $levId && $action === 'segmentos') {
        $stmt = $pdo->prepare("SELECT * FROM segmentos WHERE levantamento_id = ? ORDER BY id ASC");
        $stmt->execute([$levId]);
        jsonResponse($stmt->fetchAll());
    }

    // GET /levantamentos/{id}/confrontantes
    if ($method === 'GET' && $levId && $action === 'confrontantes') {
        $stmt = $pdo->prepare("SELECT c.*, p.nome as pessoa_nome, p.cpf_cnpj FROM confrontantes c JOIN pessoas p ON c.pessoa_id = p.id WHERE c.levantamento_id = ?");
        $stmt->execute([$levId]);
        jsonResponse($stmt->fetchAll());
    }

    // GET /levantamentos/{id}/matriculas
    if ($method === 'GET' && $levId && $action === 'matriculas') {
        $stmt = $pdo->prepare("SELECT m.*, d.nome as desenho_nome, d.codigo_sigef as desenho_codigo_sigef, d.area_sigef_ha as desenho_area_sigef_ha, COALESCE(m.numero, m.numero_matricula) as numero, COALESCE(m.numero_matricula, m.numero) as numero_matricula FROM matriculas m LEFT JOIN desenhos d ON m.desenho_id = d.id JOIN levantamentos l ON m.propriedade_id = l.propriedade_id WHERE l.id = ?");
        $stmt->execute([$levId]);
        jsonResponse(ordenarMatriculas($stmt->fetchAll()));
    }

    // POST /levantamentos/{id}/compartilhar
    if ($method === 'POST' && $levId && $action === 'compartilhar') {
        // Reaproveita o código existente: o hash do PIN depende dele, trocar o código travaria o link
        $stmt = $pdo->prepare("SELECT codigo_compartilhamento FROM levantamentos WHERE id = ?");
        $stmt->execute([$levId]);
        $codigo = (string)($stmt->fetchColumn() ?: '');
        if ($codigo === '') {
            $codigo = bin2hex(random_bytes(8));
            $stmt = $pdo->prepare("UPDATE levantamentos SET codigo_compartilhamento = ? WHERE id = ?");
            $stmt->execute([$codigo, $levId]);
        }
        jsonResponse(['codigo' => $codigo, 'message' => 'Link gerado na nuvem!']);
    }

    // GET /levantamentos
    if ($method === 'GET' && !$levId) {
        $sql = "SELECT l.*, COALESCE(l.nome, prop.nome_propriedade, prop.nome, CONCAT('Levantamento #', l.id)) as nome,
                       COALESCE(prop.nome, prop.nome_propriedade) as propriedade_nome,
                       (SELECT p2.nome FROM propriedade_proprietarios pp2 JOIN clientes c2 ON pp2.cliente_id = c2.id JOIN pessoas p2 ON c2.pessoa_id = p2.id WHERE pp2.propriedade_id = l.propriedade_id LIMIT 1) as cliente_nome,
                       (SELECT COUNT(*) FROM pontos pt WHERE pt.levantamento_id = l.id) as total_pontos
                FROM levantamentos l
                LEFT JOIN propriedades prop ON l.propriedade_id = prop.id
                ORDER BY l.id DESC";
        $stmt = $pdo->query($sql);
        jsonResponse($stmt->fetchAll());
    }

    // GET /levantamentos/{id}
    if ($method === 'GET' && $levId && !$action) {
        $stmt = $pdo->prepare("SELECT l.*, 
                                      COALESCE(l.nome, CONCAT('Levantamento #', l.id)) as nome,
                                      prop.nome_propriedade, prop.codigo_car, prop.codigo_ccir, prop.municipio, prop.uf,
                                      (SELECT COUNT(*) FROM pontos pt WHERE pt.levantamento_id = l.id) as total_pontos,
                                      (SELECT COUNT(*) FROM segmentos s WHERE s.levantamento_id = l.id) as total_segmentos
                               FROM levantamentos l
                               LEFT JOIN propriedades prop ON l.propriedade_id = prop.id
                               WHERE l.id = ?");
        $stmt->execute([$levId]);
        $lev = $stmt->fetch();
        if (!$lev) jsonResponse(['error' => 'Levantamento não encontrado.'], 404);

        $clients = [];
        if (!empty($lev['propriedade_id'])) {
            $stCli = $pdo->prepare("SELECT c.id, p.nome as nome_completo, p.cpf_cnpj, COALESCE(pp.proporcao, 100) as percentual_participacao
                                    FROM propriedade_proprietarios pp
                                    JOIN clientes c ON pp.cliente_id = c.id
                                    JOIN pessoas p ON c.pessoa_id = p.id
                                    WHERE pp.propriedade_id = ?
                                    ORDER BY pp.id ASC");
            $stCli->execute([$lev['propriedade_id']]);
            $rows = $stCli->fetchAll();
            $unicos = [];
            foreach ($rows as $r) {
                $cid = (int)$r['id'];
                if (!isset($unicos[$cid])) {
                    $unicos[$cid] = $r;
                }
            }
            $clients = array_values($unicos);
        }
        $lev['clientes'] = $clients;
        jsonResponse($lev);
    }

    // POST /levantamentos
    if ($method === 'POST' && !$levId) {
        $input = getJsonInput();
        $nome = trim($input['nome'] ?? 'Novo Levantamento');
        $stmt = $pdo->prepare("INSERT INTO levantamentos (nome, propriedade_id, cliente_id, responsavel_tecnico, status, tipo_levantamento, data_inicio, fuso_utm, meridiano_central) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)");
        $stmt->execute([
            $nome,
            $input['propriedade_id'] ?? null,
            $input['cliente_id'] ?? null,
            $input['responsavel_tecnico'] ?? null,
            $input['status'] ?? 'EM_ANDAMENTO',
            $input['tipo_levantamento'] ?? 'GEORREFERENCIAMENTO',
            $input['data_inicio'] ?? date('Y-m-d'),
            (int)($input['fuso_utm'] ?? 22),
            (int)($input['meridiano_central'] ?? -51)
        ]);
        jsonResponse(['id' => (int)$pdo->lastInsertId(), 'message' => 'Levantamento criado com sucesso!'], 201);
    }

    // POST /levantamentos/{id}/limpar-dados
    if ($method === 'POST' && $levId && $action === 'limpar-dados') {
        $stmtStatus = $pdo->prepare("SELECT status FROM levantamentos WHERE id = ?");
        $stmtStatus->execute([$levId]);
        $currLev = $stmtStatus->fetch();
        if (!$currLev) {
            jsonResponse(['error' => 'Levantamento não encontrado.'], 404);
        }
        if (($currLev['status'] ?? '') === 'ARQUIVADO') {
            jsonResponse(['error' => 'Levantamento arquivado. Não é permitido alterar dados.'], 403);
        }

        $pdo->beginTransaction();
        try {
            // 1. Segmentos
            $stmtSeg = $pdo->prepare("SELECT id FROM segmentos WHERE levantamento_id = ?");
            $stmtSeg->execute([$levId]);
            foreach ($stmtSeg->fetchAll(PDO::FETCH_COLUMN) as $sid) {
                excluirComLapide($pdo, 'segmentos', (int)$sid);
            }

            // 2. Confrontantes
            $stmtConf = $pdo->prepare("SELECT id FROM confrontantes WHERE levantamento_id = ?");
            $stmtConf->execute([$levId]);
            foreach ($stmtConf->fetchAll(PDO::FETCH_COLUMN) as $cid) {
                excluirComLapide($pdo, 'confrontantes', (int)$cid);
            }

            // 3. Pontos
            $stmtPts = $pdo->prepare("SELECT id FROM pontos WHERE levantamento_id = ?");
            $stmtPts->execute([$levId]);
            foreach ($stmtPts->fetchAll(PDO::FETCH_COLUMN) as $pid) {
                excluirComLapide($pdo, 'pontos', (int)$pid);
            }

            // 4. Reset status
            $stmtUp = $pdo->prepare("UPDATE levantamentos SET status = 'EM_ANDAMENTO' WHERE id = ?");
            $stmtUp->execute([$levId]);

            $pdo->commit();
            touchCloudSyncTimestamp($pdo);

            jsonResponse([
                'success' => true,
                'message' => 'Todos os dados do levantamento foram limpos com sucesso.'
            ]);
        } catch (\Exception $e) {
            $pdo->rollBack();
            jsonResponse(['error' => 'Erro ao limpar dados na nuvem: ' . $e->getMessage()], 500);
        }
    }

    // DELETE /levantamentos/{id}
    if ($method === 'DELETE' && $levId && !$action) {
        excluirComLapide($pdo, 'levantamentos', (int)$levId);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Levantamento excluído com sucesso!']);
    }
}

// 5. ROTAS DE PENDÊNCIAS
if (preg_match('#^/pendencias(?:/([0-9]+))?(?:/([a-zA-Z0-9_-]+))?$#', $route, $matches)) {
    $penId = isset($matches[1]) && $matches[1] !== '' ? (int)$matches[1] : null;
    $action = isset($matches[2]) ? $matches[2] : null;

    if ($method === 'GET') {
        $stmt = $pdo->query("SELECT * FROM pendencias ORDER BY status ASC, prazo ASC, id DESC");
        jsonResponse($stmt->fetchAll());
    }

    if ($method === 'POST' && !$penId) {
        $input = getJsonInput();
        $stmt = $pdo->prepare("INSERT INTO pendencias (titulo, descricao, prioridade, status, prazo, cliente_id, propriedade_id, levantamento_id) VALUES (?, ?, ?, 'PENDENTE', ?, ?, ?, ?)");
        $stmt->execute([
            $input['titulo'] ?? 'Nova Pendência',
            $input['descricao'] ?? null,
            $input['prioridade'] ?? 'MEDIA',
            $input['prazo'] ?? null,
            $input['cliente_id'] ?? null,
            $input['propriedade_id'] ?? null,
            $input['levantamento_id'] ?? null
        ]);
        jsonResponse(['id' => (int)$pdo->lastInsertId(), 'message' => 'Pendência criada!'], 201);
    }

    if ($method === 'POST' && $penId && $action === 'concluir') {
        $stmt = $pdo->prepare("UPDATE pendencias SET status = 'CONCLUIDO', data_conclusao = CURRENT_TIMESTAMP WHERE id = ?");
        $stmt->execute([$penId]);
        jsonResponse(['message' => 'Pendência concluída!']);
    }

    if ($method === 'DELETE' && $penId) {
        excluirComLapide($pdo, 'pendencias', (int)$penId);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Pendência excluída!']);
    }
}

// 6. ROTAS DE PROFISSIONAIS
if (preg_match('#^/profissionais(?:/([0-9]+))?$#', $route, $matches)) {
    $profId = isset($matches[1]) && $matches[1] !== '' ? (int)$matches[1] : null;

    if ($method === 'GET') {
        $stmt = $pdo->query("SELECT * FROM profissionais ORDER BY nome ASC");
        jsonResponse($stmt->fetchAll());
    }

    if ($method === 'POST' && !$profId) {
        $input = getJsonInput();
        $stmt = $pdo->prepare("INSERT INTO profissionais (nome, registro, codigo_credenciado, endereco, nacionalidade, formacao, cpf, rg, conselho, endereco_residencial, telefone, email) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)");
        $stmt->execute([
            $input['nome'] ?? 'Novo Profissional',
            $input['registro'] ?? null,
            $input['codigo_credenciado'] ?? null,
            $input['endereco'] ?? null,
            $input['nacionalidade'] ?? 'brasileiro(a)',
            $input['formacao'] ?? null,
            $input['cpf'] ?? null,
            $input['rg'] ?? null,
            $input['conselho'] ?? null,
            $input['endereco_residencial'] ?? null,
            $input['telefone'] ?? null,
            $input['email'] ?? null
        ]);
        jsonResponse(['id' => (int)$pdo->lastInsertId(), 'message' => 'Profissional cadastrado!'], 201);
    }

    if ($method === 'PUT' && $profId) {
        $input = getJsonInput();
        $stmt = $pdo->prepare("UPDATE profissionais SET nome = ?, registro = ?, codigo_credenciado = ?, endereco = ?, nacionalidade = ?, formacao = ?, cpf = ?, rg = ?, conselho = ?, endereco_residencial = ?, telefone = ?, email = ? WHERE id = ?");
        $stmt->execute([
            $input['nome'] ?? 'Novo Profissional',
            $input['registro'] ?? null,
            $input['codigo_credenciado'] ?? null,
            $input['endereco'] ?? null,
            $input['nacionalidade'] ?? 'brasileiro(a)',
            $input['formacao'] ?? null,
            $input['cpf'] ?? null,
            $input['rg'] ?? null,
            $input['conselho'] ?? null,
            $input['endereco_residencial'] ?? null,
            $input['telefone'] ?? null,
            $input['email'] ?? null,
            $profId
        ]);
        jsonResponse(['message' => 'Cadastro do profissional atualizado com sucesso!']);
    }

    if ($method === 'DELETE' && $profId) {
        excluirComLapide($pdo, 'profissionais', (int)$profId);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['message' => 'Profissional excluído!']);
    }
}

// 6.1 ROTAS DE HISTÓRICO DE ARQUIVOS ENVIADOS (IA & ANEXOS)
if (preg_match('#^/arquivos-enviados(?:/(verificar|[0-9]+))?$#', $route, $matches)) {
    $sub = $matches[1] ?? null;

    if ($method === 'GET' && !$sub) {
        $busca = trim((string)($_GET['busca'] ?? ''));
        $categoria = strtoupper(trim((string)($_GET['categoria'] ?? '')));
        $limite = max(1, min((int)($_GET['limite'] ?? 200), 1000));

        $where = [];
        $params = [];
        if ($categoria !== '' && !in_array($categoria, ['TODOS', 'TODAS'], true)) {
            $where[] = 'UPPER(categoria) = ?';
            $params[] = $categoria;
        }
        if ($busca !== '') {
            $like = '%' . $busca . '%';
            $where[] = "(nome_arquivo LIKE ? OR COALESCE(entidade_nome, '') LIKE ? OR COALESCE(tipo_documento, '') LIKE ? OR sha256 LIKE ? OR COALESCE(resumo_extracao, '') LIKE ?)";
            array_push($params, $like, $like, $like, $like, $like);
        }
        $whereSql = $where ? ('WHERE ' . implode(' AND ', $where)) : '';
        $sql = "SELECT * FROM arquivos_enviados_ia {$whereSql} ORDER BY enviado_em DESC, id DESC LIMIT {$limite}";
        $st = $pdo->prepare($sql);
        $st->execute($params);
        jsonResponse($st->fetchAll());
    }

    if ($method === 'POST' && $sub === 'verificar') {
        $input = getJsonInput();
        $itens = is_array($input['arquivos'] ?? null) ? $input['arquivos'] : [];
        $resultados = [];
        foreach ($itens as $item) {
            if (!is_array($item)) continue;
            $sha = strtolower(trim((string)($item['sha256'] ?? '')));
            $nome = trim((string)($item['nome_arquivo'] ?? ''));
            $tam = isset($item['tamanho_bytes']) ? (int)$item['tamanho_bytes'] : null;

            $corrHash = [];
            if ($sha !== '') {
                $stH = $pdo->prepare("SELECT * FROM arquivos_enviados_ia WHERE LOWER(sha256) = LOWER(?) ORDER BY enviado_em DESC, id DESC");
                $stH->execute([$sha]);
                $corrHash = $stH->fetchAll();
            }
            $idsHash = array_flip(array_map(fn($r) => (int)$r['id'], $corrHash));
            $corrNome = [];
            if ($nome !== '') {
                $stN = $pdo->prepare("SELECT * FROM arquivos_enviados_ia WHERE LOWER(TRIM(nome_arquivo)) = LOWER(TRIM(?)) ORDER BY enviado_em DESC, id DESC");
                $stN->execute([$nome]);
                foreach ($stN->fetchAll() as $rn) {
                    if (!isset($idsHash[(int)$rn['id']])) $corrNome[] = $rn;
                }
            }
            $resultados[] = [
                'ja_enviado' => count($corrHash) > 0,
                'mesmo_nome' => count($corrNome) > 0 && count($corrHash) === 0,
                'sha256' => $sha ?: null,
                'nome_arquivo' => $nome,
                'tamanho_bytes' => $tam,
                'correspondencias_hash' => $corrHash,
                'correspondencias_nome' => $corrNome,
            ];
        }
        jsonResponse(['resultados' => $resultados]);
    }

    if ($method === 'POST' && !$sub) {
        $input = getJsonInput();
        $nome = basename(trim((string)($input['nome_arquivo'] ?? 'arquivo')));
        $sha = strtolower(trim((string)($input['sha256'] ?? ''))) ?: hash('sha256', $nome);
        $ext = strtolower(pathinfo($nome, PATHINFO_EXTENSION));
        $ext = $ext ? ('.' . $ext) : '';
        $tam = (int)($input['tamanho_bytes'] ?? 0);
        $categoria = strtoupper(trim((string)($input['categoria'] ?? 'OUTRO')));
        $tipoDoc = strtoupper(trim((string)($input['tipo_documento'] ?? ''))) ?: null;
        $entTipo = strtolower(trim((string)($input['entidade_tipo'] ?? ''))) ?: null;
        $entId = isset($input['entidade_id']) && $input['entidade_id'] !== '' ? (int)$input['entidade_id'] : null;
        $entNome = $input['entidade_nome'] ?? null;
        $origem = $input['origem_envio'] ?? 'UI_UPLOAD';
        $resumo = $input['resumo_extracao'] ?? null;

        $stInsert = $pdo->prepare(
            "INSERT INTO arquivos_enviados_ia (sha256, nome_arquivo, extensao, tamanho_bytes, categoria, tipo_documento, entidade_tipo, entidade_id, entidade_nome, origem_envio, resumo_extracao)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        );
        $stInsert->execute([$sha, $nome, $ext, $tam, $categoria, $tipoDoc, $entTipo, $entId, $entNome, $origem, $resumo]);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['id' => (int)$pdo->lastInsertId(), 'sha256' => $sha, 'nome_arquivo' => $nome], 201);
    }

    if ($method === 'DELETE' && $sub && ctype_digit((string)$sub)) {
        excluirComLapide($pdo, 'arquivos_enviados_ia', (int)$sub);
        touchCloudSyncTimestamp($pdo);
        jsonResponse(['sucesso' => true, 'message' => 'Registro removido do histórico de arquivos enviados.']);
    }
}

/**
 * Sincroniza dinamicamente linhas de uma tabela filtrando estritamente pelas colunas que existem no MySQL
 */
function syncTableRows(PDO $pdo, string $table, array $rows): void {
    if (empty($rows)) return;

    // Nunca ressuscita registros excluídos (lápides em registros_excluidos): um PC desatualizado
    // reenviando uma linha já apagada em outro computador seria devolvida à nuvem.
    // No SQLite a tabela de vínculos se chama propriedade_clientes; no MySQL, propriedade_proprietarios.
    $nomesTabela = [$table];
    if ($table === 'propriedade_proprietarios') $nomesTabela[] = 'propriedade_clientes';
    try {
        $in = implode(',', array_fill(0, count($nomesTabela), '?'));
        $stT = $pdo->prepare("SELECT DISTINCT registro_id FROM registros_excluidos WHERE tabela IN ({$in})");
        $stT->execute($nomesTabela);
        $lapides = array_flip(array_map('intval', $stT->fetchAll(PDO::FETCH_COLUMN)));
        if (!empty($lapides)) {
            $rows = array_values(array_filter($rows, fn($r) => !isset($r['id']) || !isset($lapides[(int)$r['id']])));
            if (empty($rows)) return;
        }
    } catch (Exception $e) {}

    $colsStmt = $pdo->query("SHOW COLUMNS FROM `{$table}`");
    $existing = [];
    while ($c = $colsStmt->fetch()) {
        $existing[$c['Field']] = true;
    }

    foreach ($rows as $r) {
        $valid = [];
        foreach ($r as $k => $v) {
            if (isset($existing[$k])) {
                $valid[$k] = $v;
            }
        }
        if (empty($valid)) continue;

        $fields = array_keys($valid);
        $placeholders = array_fill(0, count($fields), '?');
        $updates = [];
        // Merge por registro (o último a editar vence): com updated_at disponível, a linha existente só é
        // sobrescrita se a recebida for mais nova (ou se a existente não tiver carimbo). O updated_at é
        // atribuído por último porque o MySQL avalia as atribuições da esquerda para a direita.
        $comMerge = isset($existing['updated_at']) && array_key_exists('updated_at', $valid);
        $cond = "(`updated_at` IS NULL OR VALUES(`updated_at`) > `updated_at`)";
        foreach ($fields as $f) {
            if ($f === 'id' || ($comMerge && $f === 'updated_at')) continue;
            $updates[] = $comMerge
                ? "`{$f}` = IF({$cond}, VALUES(`{$f}`), `{$f}`)"
                : "`{$f}` = VALUES(`{$f}`)";
        }
        if ($comMerge) {
            $updates[] = "`updated_at` = IF({$cond}, VALUES(`updated_at`), `updated_at`)";
        }
        $sql = "INSERT INTO `{$table}` (`" . implode("`, `", $fields) . "`) VALUES (" . implode(", ", $placeholders) . ")";
        if (!empty($updates)) {
            $sql .= " ON DUPLICATE KEY UPDATE " . implode(", ", $updates);
        }
        try {
            $stmt = $pdo->prepare($sql);
            $stmt->execute(array_values($valid));
        } catch (PDOException $e) {
            // Uma linha inválida (UNIQUE/tipo) não pode impedir o salvamento de todas as outras
            $GLOBALS['sync_ignorados'][] = "{$table}#" . ($valid['id'] ?? '?') . ': ' . $e->getMessage();
        }
    }
}

// 7. ROTA DE CARGA EM MASSA / MIGRAÇÃO INICIAL (Sync do PC para a Nuvem)
if ($route === '/sync/batch' && $method === 'POST') {
    $pdo = getDb();
    $authUser = requireAuth($pdo);
    $input = getJsonInput();
    if (!isset($input['data'])) {
        jsonResponse(['error' => 'Payload de sincronização inválido.'], 400);
    }

    $data = $input['data'];
    $GLOBALS['sync_ignorados'] = [];
    $pdo->exec("SET FOREIGN_KEY_CHECKS=0");
    $pdo->exec("SET @gg_sync = 1"); // triggers de updated_at não sobrescrevem o carimbo vindo do PC
    $pdo->beginTransaction();
    try {
        if (!empty($data['pessoas'])) {
            syncTableRows($pdo, 'pessoas', $data['pessoas']);
        }
        if (!empty($data['profissionais'])) {
            syncTableRows($pdo, 'profissionais', $data['profissionais']);
        }
        if (!empty($data['clientes'])) {
            foreach ($data['clientes'] as &$c) {
                if (!empty($c['senha_gov'])) {
                    $c['senha_gov'] = encryptGovPassword($c['senha_gov']);
                }
            }
            unset($c);
            syncTableRows($pdo, 'clientes', $data['clientes']);
        }
        if (!empty($data['propriedades'])) {
            foreach ($data['propriedades'] as &$p) {
                $nome = $p['nome_propriedade'] ?? ($p['nome'] ?? 'Sem Nome');
                $p['nome'] = $nome;
                $p['nome_propriedade'] = $nome;
            }
            unset($p);
            syncTableRows($pdo, 'propriedades', $data['propriedades']);
        }
        if (!empty($data['propriedade_clientes'])) {
            foreach ($data['propriedade_clientes'] as &$pc) {
                if (isset($pc['percentual_participacao'])) {
                    $pc['proporcao'] = $pc['percentual_participacao'];
                }
            }
            unset($pc);
            syncTableRows($pdo, 'propriedade_proprietarios', $data['propriedade_clientes']);
        }
        if (!empty($data['desenhos'])) {
            syncTableRows($pdo, 'desenhos', $data['desenhos']);
        }
        if (!empty($data['matriculas'])) {
            foreach ($data['matriculas'] as &$m) {
                $num = $m['numero_matricula'] ?? ($m['numero'] ?? 'S/N');
                $m['numero'] = $num;
                $m['numero_matricula'] = $num;
                if (isset($m['livro_registro'])) $m['livro'] = $m['livro'] ?? $m['livro_registro'];
                if (isset($m['livro'])) $m['livro_registro'] = $m['livro_registro'] ?? $m['livro'];
                if (isset($m['folha_registro'])) $m['folha'] = $m['folha'] ?? $m['folha_registro'];
                if (isset($m['folha'])) $m['folha_registro'] = $m['folha_registro'] ?? $m['folha'];
                if (isset($m['caminho_arquivo_pdf'])) $m['caminho_pdf'] = $m['caminho_pdf'] ?? $m['caminho_arquivo_pdf'];
                if (isset($m['caminho_pdf'])) $m['caminho_arquivo_pdf'] = $m['caminho_arquivo_pdf'] ?? $m['caminho_pdf'];
            }
            unset($m);
            syncTableRows($pdo, 'matriculas', $data['matriculas']);
        }
        if (!empty($data['levantamentos'])) {
            foreach ($data['levantamentos'] as &$l) {
                $l['nome'] = $l['nome'] ?? ('Levantamento #' . $l['id']);
            }
            unset($l);
            syncTableRows($pdo, 'levantamentos', $data['levantamentos']);
        }
        if (!empty($data['pontos'])) {
            foreach ($data['pontos'] as &$pt) {
                // Preserva lat/lon/alt brutos e lat_corrigido/lon_corrigido/alt_corrigido separadamente
                $altEfetiva = $pt['alt_corrigido'] ?? ($pt['alt'] ?? null);
                $este = $pt['e_original'] ?? ($pt['este'] ?? null);
                $norte = $pt['n_original'] ?? ($pt['norte'] ?? null);
                $pt['altitude'] = $altEfetiva;
                $pt['este'] = $este;
                $pt['norte'] = $norte;
            }
            unset($pt);
            syncTableRows($pdo, 'pontos', $data['pontos']);
        }
        if (!empty($data['segmentos'])) {
            syncTableRows($pdo, 'segmentos', $data['segmentos']);
        }
        if (!empty($data['pendencias'])) {
            syncTableRows($pdo, 'pendencias', $data['pendencias']);
        }
        if (!empty($data['confrontantes'])) {
            foreach ($data['confrontantes'] as &$cf) {
                if (isset($cf['cns_confrontante'])) $cf['cns_cartorio'] = $cf['cns_cartorio'] ?? $cf['cns_confrontante'];
                if (isset($cf['cns_cartorio'])) $cf['cns_confrontante'] = $cf['cns_confrontante'] ?? $cf['cns_cartorio'];
                if (isset($cf['matricula_imovel'])) $cf['matricula_confrontante'] = $cf['matricula_confrontante'] ?? $cf['matricula_imovel'];
                if (isset($cf['matricula_confrontante'])) $cf['matricula_imovel'] = $cf['matricula_imovel'] ?? $cf['matricula_confrontante'];
                if (isset($cf['nome_propriedade'])) $cf['descricao_imovel'] = $cf['descricao_imovel'] ?? $cf['nome_propriedade'];
                if (isset($cf['descricao_imovel'])) $cf['nome_propriedade'] = $cf['nome_propriedade'] ?? $cf['descricao_imovel'];
            }
            unset($cf);
            syncTableRows($pdo, 'confrontantes', $data['confrontantes']);
        }
        if (!empty($data['confrontante_coproprietarios'])) {
            syncTableRows($pdo, 'confrontante_coproprietarios', $data['confrontante_coproprietarios']);
        }
        if (!empty($data['confrontante_envolvidos_usufruto'])) {
            syncTableRows($pdo, 'confrontante_envolvidos_usufruto', $data['confrontante_envolvidos_usufruto']);
        }
        if (!empty($data['cliente_documentos'])) {
            foreach ($data['cliente_documentos'] as &$cd) {
                if (isset($cd['numero'])) $cd['numero_documento'] = $cd['numero_documento'] ?? $cd['numero'];
                if (isset($cd['numero_documento'])) $cd['numero'] = $cd['numero'] ?? $cd['numero_documento'];
                if (isset($cd['arquivo_path'])) $cd['caminho_arquivo'] = $cd['caminho_arquivo'] ?? $cd['arquivo_path'];
                if (isset($cd['caminho_arquivo'])) $cd['arquivo_path'] = $cd['arquivo_path'] ?? $cd['caminho_arquivo'];
                if (isset($cd['arquivo_nome'])) $cd['nome_arquivo_original'] = $cd['nome_arquivo_original'] ?? $cd['arquivo_nome'];
                if (isset($cd['nome_arquivo_original'])) $cd['arquivo_nome'] = $cd['arquivo_nome'] ?? $cd['nome_arquivo_original'];
            }
            unset($cd);
            syncTableRows($pdo, 'cliente_documentos', $data['cliente_documentos']);
        }
        if (!empty($data['alteracoes_sigef'])) {
            syncTableRows($pdo, 'alteracoes_sigef', $data['alteracoes_sigef']);
        }
        if (!empty($data['arquivos_enviados_ia'])) {
            syncTableRows($pdo, 'arquivos_enviados_ia', $data['arquivos_enviados_ia']);
        }
        foreach (['banco_pontos', 'anuencias_confrontantes'] as $tExtra) {
            if (!empty($data[$tExtra])) {
                syncTableRows($pdo, $tExtra, $data[$tExtra]);
            }
        }

        // Aplica exclusões (lápides) vindas do PC. Só tabelas sincronizáveis; o PC chama o vínculo
        // de propriedade_clientes e a nuvem guarda em propriedade_proprietarios (apaga nas duas por segurança).
        if (!empty($input['exclusoes'])) {
            foreach ($input['exclusoes'] as $exc) {
                $t = preg_replace('/[^a-zA-Z0-9_]/', '', (string)($exc['tabela'] ?? ''));
                $rid = (int)($exc['registro_id'] ?? 0);
                $alvos = ($t === 'propriedade_clientes' || $t === 'propriedade_proprietarios')
                    ? ['propriedade_proprietarios', 'propriedade_clientes']
                    : [$t];
                if (!$rid || !in_array($alvos[0], SYNC_TABELAS_MYSQL, true)) continue;
                try {
                    foreach ($alvos as $alvo) {
                        try { $pdo->prepare("DELETE FROM `{$alvo}` WHERE id = ?")->execute([$rid]); } catch (Exception $e) {}
                    }
                    registrarLapide($pdo, $t, $rid, isset($exc['excluido_em']) ? (string)$exc['excluido_em'] : null);
                } catch (Exception $e) {}
            }
        }

        $nowTs = touchCloudSyncTimestamp($pdo);

        $pdo->commit();
        $pdo->exec("SET FOREIGN_KEY_CHECKS=1");
        jsonResponse([
            'status' => 'success',
            'usuario' => $authUser['email'],
            'cloud_timestamp' => $nowTs,
            'ignorados' => count($GLOBALS['sync_ignorados']),
            'ignorados_detalhe' => array_slice($GLOBALS['sync_ignorados'], 0, 20),
            'message' => 'Todos os dados foram sincronizados com o MySQL com sucesso!'
        ]);
    } catch (Exception $e) {
        $pdo->rollBack();
        $pdo->exec("SET FOREIGN_KEY_CHECKS=1");
        jsonResponse(['error' => 'Falha na sincronização em lote: ' . $e->getMessage()], 500);
    }
}

// 7.1 ROTA DE CHECAGEM RÁPIDA DE ALTERAÇÕES EM TEMPO REAL (Heartbeat de Sincronização)
if (($route === '/sync/check' || (isset($_GET['action']) && $_GET['action'] === 'sync_check')) && $method === 'GET') {
    $pdo = getDb();
    $authUser = requireAuth($pdo);

    $cloudTs = 0;
    try {
        $st = $pdo->prepare("SELECT valor FROM configuracoes WHERE chave = 'cloud_last_sync_ts' LIMIT 1");
        $st->execute();
        $val = $st->fetchColumn();
        if ($val) $cloudTs = (int)$val;
    } catch (Exception $e) {}

    jsonResponse([
        'status' => 'success',
        'cloud_timestamp' => $cloudTs,
        'server_time' => time(),
        'usuario' => $authUser['email']
    ]);
}

// 8. ROTA DE DOWNLOAD / PULL DE DADOS (Sync da Nuvem para o PC Local)
if ($route === '/sync/pull' && $method === 'GET') {
    $pdo = getDb();
    $authUser = requireAuth($pdo);

    $tables = SYNC_TABELAS_MYSQL;

    $payload = [];
    foreach ($tables as $t) {
        try {
            $stmt = $pdo->query("SELECT * FROM `{$t}`");
            $rows = $stmt->fetchAll(PDO::FETCH_ASSOC);

            if ($t === 'clientes') {
                foreach ($rows as &$c) {
                    if (!empty($c['senha_gov'])) {
                        // Segue cifrada (nunca em texto puro pela rede); formatos antigos são convertidos ao atual
                        $c['senha_gov'] = govNormalizarParaAtual((string)$c['senha_gov']);
                    }
                }
                unset($c);
            }
            $payload[$t] = $rows;
        } catch (Exception $e) {
            $payload[$t] = [];
        }
    }

    $cloudTs = time();
    try {
        $st = $pdo->prepare("SELECT valor FROM configuracoes WHERE chave = 'cloud_last_sync_ts' LIMIT 1");
        $st->execute();
        $val = $st->fetchColumn();
        if ($val) $cloudTs = (int)$val;
    } catch (Exception $e) {}

    // Lápides incrementais: o cliente informa o último id de exclusão que já aplicou
    // (exclusoes_desde) e recebe todas as posteriores, sem limite. Primeiro pull = desde 0 = todas.
    $exclusoesDesde = max(0, (int)($_GET['exclusoes_desde'] ?? 0));
    $exclusoesCloud = [];
    $exclusoesMaxId = $exclusoesDesde;
    try {
        $stExc = $pdo->prepare("SELECT id, tabela, registro_id, excluido_em FROM registros_excluidos WHERE id > ? ORDER BY id ASC");
        $stExc->execute([$exclusoesDesde]);
        $exclusoesCloud = $stExc->fetchAll(PDO::FETCH_ASSOC);
        if (!empty($exclusoesCloud)) {
            $exclusoesMaxId = (int)end($exclusoesCloud)['id'];
        }
    } catch (Exception $e) {}

    jsonResponse([
        'status' => 'success',
        'timestamp' => time(),
        'cloud_timestamp' => $cloudTs,
        'usuario' => $authUser['email'],
        'data' => $payload,
        'exclusoes' => $exclusoesCloud,
        'exclusoes_max_id' => $exclusoesMaxId
    ]);
}

// Rota não encontrada
jsonResponse(['error' => 'Rota não encontrada: ' . $route], 404);

