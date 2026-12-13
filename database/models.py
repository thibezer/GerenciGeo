import logging
from database.municipios_pr import MUNICIPIOS_PARANA

logger = logging.getLogger(__name__)

def create_tables(conn):
    """Executa os scripts DDL de criação inicial do banco respeitando a hierarquia de chaves estrangeiras"""
    scripts = [
        """
        CREATE TABLE IF NOT EXISTS profissionais (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            registro TEXT NOT NULL,          
            codigo_credenciado TEXT NOT NULL, 
            contador_m INTEGER DEFAULT 0,    
            contador_p INTEGER DEFAULT 0,    
            contador_v INTEGER DEFAULT 0,    
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            endereco TEXT,
            nacionalidade TEXT DEFAULT 'brasileiro(a)',
            formacao TEXT,
            cpf TEXT,
            rg TEXT,
            conselho TEXT,
            endereco_residencial TEXT,
            telefone TEXT,
            email TEXT
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS pessoas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            cpf_cnpj TEXT UNIQUE,
            rg TEXT,
            genero TEXT DEFAULT 'M',
            nacionalidade TEXT,
            profissao TEXT,
            estado_civil TEXT,
            regime_bens TEXT,
            endereco_completo TEXT,
            nome_conjuge TEXT,
            cpf_conjuge TEXT,
            rg_conjuge TEXT,
            genero_conjuge TEXT,
            nacionalidade_conjuge TEXT,
            profissao_conjuge TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pessoa_id INTEGER NOT NULL,
            profissional_id INTEGER,
            data_nascimento_fundacao DATE,
            email TEXT,
            telefone TEXT,
            cidade TEXT,
            estado TEXT,
            cep TEXT,
            sexo TEXT DEFAULT 'M',
            senha_gov TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE CASCADE,
            FOREIGN KEY (profissional_id) REFERENCES profissionais(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS cliente_metadados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_cliente INTEGER NOT NULL,
            chave TEXT NOT NULL,
            valor TEXT,
            FOREIGN KEY (id_cliente) REFERENCES clientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS cliente_historico_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_cliente INTEGER NOT NULL,
            campo_alterado TEXT NOT NULL,
            valor_antigo TEXT,
            valor_novo TEXT,
            data_alteracao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (id_cliente) REFERENCES clientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS cliente_acesso_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_cliente INTEGER NOT NULL,
            tipo_dado TEXT NOT NULL,
            acao TEXT NOT NULL,
            usuario TEXT DEFAULT 'Operador Local',
            ip_origem TEXT,
            data_acesso TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (id_cliente) REFERENCES clientes(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS cliente_documentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pessoa_id INTEGER NOT NULL,
            tipo_documento TEXT NOT NULL,
            numero TEXT NOT NULL,
            orgao_emissor TEXT,
            uf_emissor TEXT,
            categoria_cnh TEXT,
            data_emissao DATE,
            data_validade DATE,
            observacoes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS propriedades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_propriedade TEXT NOT NULL,
            codigo_car TEXT,
            codigo_ccir TEXT,
            caminho_arquivo_car TEXT,
            caminho_arquivo_ccir TEXT,
            municipio TEXT NOT NULL,
            uf TEXT NOT NULL CHECK(length(uf) = 2),
            cns_ri TEXT,
            oficio_ri TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS cartorios_ri (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cns TEXT NOT NULL UNIQUE,
            oficio TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS municipio_cartorios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            municipio TEXT NOT NULL COLLATE NOCASE,
            uf TEXT NOT NULL,
            cns TEXT NOT NULL DEFAULT '',
            oficio TEXT NOT NULL DEFAULT '',
            cartorio TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (municipio, uf, cns)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS propriedade_clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            propriedade_id INTEGER NOT NULL,
            cliente_id INTEGER NOT NULL,
            percentual_participacao REAL,    
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE,
            FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE,
            UNIQUE (propriedade_id, cliente_id)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS desenhos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            propriedade_id INTEGER NOT NULL,
            nome TEXT,
            codigo_sigef TEXT,
            area_sigef_ha REAL,
            caminho_arquivo_memorial_sigef TEXT,
            caminho_arquivo_mapa_sigef TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS matriculas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            propriedade_id INTEGER NOT NULL,
            desenho_id INTEGER,
            numero_matricula TEXT NOT NULL,
            ccir TEXT,
            itr TEXT,
            area_ha REAL,
            area_sigef_ha REAL,
            cri_comarca TEXT,
            cri_circunscricao TEXT,
            livro_registro TEXT,
            folha_registro TEXT,
            valor_itr REAL,
            denominacao TEXT,
            georreferenciamento TEXT,
            caminho_arquivo_pdf TEXT,
            caminho_arquivo_pdf_limpo TEXT,
            caminho_arquivo_memorial_sigef TEXT,
            caminho_arquivo_mapa_sigef TEXT,
            matricula_origem_desenho_id INTEGER REFERENCES matriculas(id),
            cnm TEXT,
            municipio_localizacao TEXT,
            uf_localizacao TEXT,
            data_abertura TEXT,
            data_emissao_certidao TEXT,
            tipo_certidao TEXT,
            onus_ativos TEXT,
            reserva_legal_ha REAL,
            confrontantes_estruturados TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE,
            FOREIGN KEY (desenho_id) REFERENCES desenhos(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS matricula_historico_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_matricula INTEGER NOT NULL,
            campo_alterado TEXT NOT NULL,
            valor_antigo TEXT,
            valor_novo TEXT,
            data_alteracao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (id_matricula) REFERENCES matriculas(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS levantamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            propriedade_id INTEGER NOT NULL,
            profissional_id INTEGER NOT NULL,
            data_inicio DATE NOT NULL,
            pasta_projeto TEXT,
            status TEXT DEFAULT 'EM_ANDAMENTO' CHECK(status IN ('EM_ANDAMENTO', 'CONCLUIDO', 'ARQUIVADO')),
            numero_trt TEXT,
            data_trt TEXT,
            codigo_compartilhamento TEXT UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE,
            FOREIGN KEY (profissional_id) REFERENCES profissionais(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS pontos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            matricula_id INTEGER,
            desenho_id INTEGER,
            nome_vertice TEXT NOT NULL,       
            nome_original TEXT,
            tipo_ponto TEXT NOT NULL CHECK(tipo_ponto IN ('M','P','V','B')),
            lat REAL,
            lon REAL,
            alt REAL,
            ordem_caminhamento INTEGER,       
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            
            -- Rastreabilidade Geodésica Avançada (Manifesto v2.2.0)
            n_original REAL,
            e_original REAL,
            alt_original REAL,
            lat_corrigido REAL,
            lon_corrigido REAL,
            alt_corrigido REAL,
            sigma_n REAL,
            sigma_e REAL,
            sigma_z REAL,
            arquivo_rinex TEXT,
            arquivo_resultado_ppp TEXT,
            
            -- Múltiplas Bases, Estados de Rover e Ajuste de Caminhamento
            status_ponto TEXT DEFAULT 'BRUTO' CHECK(status_ponto IN ('BRUTO', 'CORRIGIDO')),
            ponto_base_id INTEGER,
            metodo_posicionamento TEXT DEFAULT 'PG1',
            arquivo_origem TEXT,
            ignorar_poligono INTEGER DEFAULT 0 CHECK(ignorar_poligono IN (0, 1)),
            origem_homologada INTEGER DEFAULT 0,
            confrontante_id INTEGER,
            ponto_vizinho INTEGER DEFAULT 0 CHECK(ponto_vizinho IN (0, 1)),
            dados_vizinho_json TEXT,
            sequencia_travada_id TEXT,
            
            -- Separação do Ciclo de Vida e Coordenadas Canônicas UTM (V3.0)
            camada_ciclo_vida TEXT DEFAULT 'CAMPO' CHECK(camada_ciclo_vida IN ('CAMPO', 'PERIMETRO', 'HOMOLOGADO', 'VIZINHO')),
            n_corrigido REAL,
            e_corrigido REAL,
            fuso_utm INTEGER DEFAULT 22,
            hemisferio TEXT DEFAULT 'S',
            delta_n REAL,
            delta_e REAL,
            delta_h REAL,
            delta_3d REAL,
            codigo_sigef TEXT,
            ponto_origem_id INTEGER,
            
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE SET NULL,
            FOREIGN KEY (desenho_id) REFERENCES desenhos(id) ON DELETE SET NULL,
            FOREIGN KEY (ponto_base_id) REFERENCES pontos(id) ON DELETE SET NULL,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE SET NULL,
            FOREIGN KEY (ponto_origem_id) REFERENCES pontos(id) ON DELETE SET NULL,
            UNIQUE(levantamento_id, matricula_id, nome_vertice, tipo_ponto)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS confrontantes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pessoa_id INTEGER,
            levantamento_id INTEGER NOT NULL,
            nome TEXT,
            cpf_cnpj TEXT,
            tipo_relacao TEXT,
            rg TEXT,
            nacionalidade TEXT DEFAULT 'brasileiro(a)',
            profissao TEXT,
            estado_civil TEXT,
            regime_bens TEXT,
            endereco_completo TEXT,
            nome_conjuge TEXT,
            cpf_conjuge TEXT,
            rg_conjuge TEXT,
            matricula_imovel TEXT,
            lote TEXT,
            cns_confrontante TEXT, -- ADICIONADO CONFORME PLANO v2.3
            caminho_matricula_pdf TEXT,
            nome_propriedade TEXT,
            codigo_incra_imovel TEXT,
            coproprietarios_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE SET NULL,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS confrontante_coproprietarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            confrontante_id INTEGER NOT NULL,
            pessoa_id INTEGER,
            nome TEXT NOT NULL,
            cpf_cnpj TEXT,
            rg TEXT,
            genero TEXT DEFAULT 'M',
            nacionalidade TEXT DEFAULT 'brasileiro(a)',
            profissao TEXT,
            estado_civil TEXT,
            regime_bens TEXT,
            endereco_completo TEXT,
            nome_conjuge TEXT,
            cpf_conjuge TEXT,
            rg_conjuge TEXT,
            genero_conjuge TEXT DEFAULT 'F',
            nacionalidade_conjuge TEXT DEFAULT 'brasileiro(a)',
            profissao_conjuge TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE CASCADE,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS confrontante_envolvidos_usufruto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            confrontante_id INTEGER NOT NULL,
            pessoa_id INTEGER,
            papel TEXT NOT NULL DEFAULT 'DONATARIO' CHECK(papel IN ('USUFRUTUARIO', 'DONATARIO', 'NU_PROPRIETARIO', 'COPROPRIETARIO', 'PROPRIETARIO', 'POSSUIDOR')),
            nome TEXT NOT NULL,
            cpf_cnpj TEXT,
            rg TEXT,
            rg_orgao TEXT,
            rg_uf TEXT,
            genero TEXT DEFAULT 'M',
            nacionalidade TEXT DEFAULT 'brasileiro(a)',
            profissao TEXT,
            estado_civil TEXT,
            regime_bens TEXT,
            endereco_completo TEXT,
            nome_conjuge TEXT,
            cpf_conjuge TEXT,
            rg_conjuge TEXT,
            rg_orgao_conjuge TEXT,
            rg_uf_conjuge TEXT,
            genero_conjuge TEXT DEFAULT 'F',
            nacionalidade_conjuge TEXT DEFAULT 'brasileiro(a)',
            profissao_conjuge TEXT,
            assina INTEGER DEFAULT 1,
            conjuge_assina INTEGER DEFAULT 1,
            ordem INTEGER DEFAULT 0,
            observacao TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE CASCADE,
            FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS segmentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            matricula_id INTEGER,
            desenho_id INTEGER,
            ponto_inicio_id INTEGER NOT NULL,
            ponto_fim_id INTEGER NOT NULL,
            confrontante_id INTEGER,
            tipo_limite_sigef TEXT NOT NULL,
            metodo_posicionamento_sigef TEXT NOT NULL,
            origem_homologada INTEGER DEFAULT 0,
            anuencia_assinada INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE SET NULL,
            FOREIGN KEY (desenho_id) REFERENCES desenhos(id) ON DELETE SET NULL,
            FOREIGN KEY (ponto_inicio_id) REFERENCES pontos(id) ON DELETE CASCADE,
            FOREIGN KEY (ponto_fim_id) REFERENCES pontos(id) ON DELETE CASCADE,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE SET NULL
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS municipios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            uf TEXT NOT NULL,
            UNIQUE(nome, uf)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS historico_rinex (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            arquivo_nome TEXT NOT NULL,
            arquivo_tamanho INTEGER NOT NULL,
            arquivo_path TEXT NOT NULL,
            ponto_nome TEXT,
            data_inicio TIMESTAMP,
            data_fim TIMESTAMP,
            latitude REAL,
            longitude REAL,
            sucesso BOOLEAN NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS pendencias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            descricao TEXT,
            status TEXT DEFAULT 'PENDENTE' CHECK(status IN ('PENDENTE', 'CONCLUIDO')),
            prioridade TEXT DEFAULT 'MEDIA' CHECK(prioridade IN ('ALTA', 'MEDIA', 'BAIXA')),
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS anuencias_confrontantes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            confrontante_id INTEGER NOT NULL,
            status_anuencia TEXT DEFAULT 'PENDENTE' CHECK(status_anuencia IN ('PENDENTE', 'GERADO', 'ASSINADO', 'DISPENSADO')),
            caminho_documento_assinado TEXT,
            data_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE CASCADE,
            UNIQUE(levantamento_id, confrontante_id)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS historico_alteracoes_campo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            tipo_evento TEXT NOT NULL,
            descricao TEXT NOT NULL,
            dados_detalhados TEXT,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS logs_auditoria_seguranca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            rota TEXT NOT NULL,
            metodo TEXT NOT NULL,
            usuario TEXT DEFAULT 'Operador_Sistema',
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS banco_pontos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profissional_id INTEGER NOT NULL,
            levantamento_id INTEGER,
            matricula_id INTEGER,
            desenho_id INTEGER,
            tipo_ponto TEXT NOT NULL CHECK(tipo_ponto IN ('M', 'P', 'V', 'B')),
            numero INTEGER NOT NULL,
            codigo_completo TEXT NOT NULL,
            norte REAL,
            este REAL,
            altitude REAL,
            lat REAL,
            lon REAL,
            sigma_n REAL,
            sigma_e REAL,
            sigma_z REAL,
            metodo_posicionamento TEXT,
            tipo_limite TEXT,
            cns_confrontante TEXT,
            matricula_confrontante TEXT,
            confrontante_descritivo TEXT,
            planilha_origem TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (profissional_id) REFERENCES profissionais(id) ON DELETE CASCADE,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE SET NULL,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE,
            FOREIGN KEY (desenho_id) REFERENCES desenhos(id) ON DELETE SET NULL,
            UNIQUE(levantamento_id, planilha_origem, codigo_completo)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS alteracoes_sigef (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            planilha_origem TEXT NOT NULL,
            codigo_completo TEXT NOT NULL,
            campo TEXT NOT NULL,
            valor_original TEXT,
            valor_novo TEXT,
            status TEXT NOT NULL DEFAULT 'pendente' CHECK(status IN ('pendente', 'lancado')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            lancado_em TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_alteracoes_sigef_lev ON alteracoes_sigef(levantamento_id, status);
        """,
        """
        CREATE TABLE IF NOT EXISTS documentos_emitidos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            matricula_id INTEGER NOT NULL,
            desenho_id INTEGER,
            confrontante_id INTEGER,
            tipo_peca TEXT NOT NULL,
            sigla_peca TEXT NOT NULL,
            codigo_documento TEXT NOT NULL,
            hash_conteudo TEXT NOT NULL,
            lote_id TEXT,
            status TEXT NOT NULL DEFAULT 'IMPRESSO' CHECK(status IN ('IMPRESSO', 'CANCELADO')),
            emitido_por TEXT DEFAULT 'Operador',
            emitido_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_docs_emitidos_lookup
            ON documentos_emitidos(levantamento_id, matricula_id, tipo_peca, confrontante_id, emitido_em DESC);
        """,
        """
        CREATE TABLE IF NOT EXISTS ccir_cadastros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo_imovel TEXT NOT NULL,
            denominacao TEXT,
            codigo_municipio TEXT,
            municipio TEXT,
            uf TEXT,
            area_total REAL,
            titular TEXT,
            natureza_juridica TEXT,
            condicao_pessoa TEXT,
            percentual_detencao REAL,
            pais TEXT,
            arquivo_origem TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_ccir_codigo ON ccir_cadastros(codigo_imovel);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_ccir_titular ON ccir_cadastros(titular);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_ccir_municipio ON ccir_cadastros(municipio);
        """,
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reset_password_token TEXT,
            reset_password_expires DATETIME,
            is_blocked INTEGER DEFAULT 0,
            profile_image TEXT,
            cep TEXT,
            logradouro TEXT,
            numero TEXT,
            complemento TEXT,
            bairro TEXT,
            cidade TEXT,
            estado TEXT
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
        """,
        """
        CREATE TABLE IF NOT EXISTS user_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_user_tokens_user ON user_tokens(user_id);
        """,
        """
        CREATE TABLE IF NOT EXISTS registros_excluidos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tabela TEXT NOT NULL,
            registro_id INTEGER NOT NULL,
            excluido_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_reg_excluidos ON registros_excluidos(tabela, registro_id);
        """,
        """
        CREATE TABLE IF NOT EXISTS arquivos_enviados_ia (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sha256 TEXT NOT NULL,
            nome_arquivo TEXT NOT NULL,
            extensao TEXT,
            tamanho_bytes INTEGER DEFAULT 0,
            categoria TEXT NOT NULL DEFAULT 'OUTRO',
            tipo_documento TEXT,
            entidade_tipo TEXT,
            entidade_id INTEGER,
            entidade_nome TEXT,
            origem_envio TEXT DEFAULT 'IA_CHAT',
            caminho_origem TEXT,
            caminho_arquivado TEXT,
            resumo_extracao TEXT,
            enviado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_arq_enviados_sha256 ON arquivos_enviados_ia(sha256);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_arq_enviados_nome ON arquivos_enviados_ia(nome_arquivo);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_arq_enviados_entidade ON arquivos_enviados_ia(entidade_tipo, entidade_id);
        """
    ]

    try:
        cursor = conn.cursor()
        for script in scripts:
            cursor.execute(script)
        logger.info("Tabelas SQLite verificadas/criadas com sucesso.")

        # Seed inicial de usuário padrão na tabela users (se vazia)
        try:
            cursor.execute("SELECT COUNT(*) FROM users")
            row_count = cursor.fetchone()
            if row_count and row_count[0] == 0:
                import bcrypt
                hashed_pwd = bcrypt.hashpw("admin123".encode("utf-8"), bcrypt.gensalt(10)).decode("utf-8")
                cursor.execute(
                    """
                    INSERT INTO users (name, email, password, role, is_blocked)
                    VALUES (?, ?, ?, 'admin', 0)
                    """,
                    ("Administrador", "admin@gerencigeo.com.br", hashed_pwd)
                )
                logger.info("Usuário administrador padrão criado com sucesso: admin@gerencigeo.com.br")
        except Exception as seed_err:
            logger.warning(f"Não foi possível criar o seed de usuário inicial: {seed_err}")
        
        # Migração Automática Avançada (Manifesto v2.2.0)
        # Adiciona dinamicamente as colunas do "Antes e Depois" geodésico se elas não existirem no banco físico
        colunas_novas = [
            ("nome_original", "TEXT"),
            ("n_original", "REAL"),
            ("e_original", "REAL"),
            ("alt_original", "REAL"),
            ("lat_corrigido", "REAL"),
            ("lon_corrigido", "REAL"),
            ("alt_corrigido", "REAL"),
            ("sigma_n", "REAL"),
            ("sigma_e", "REAL"),
            ("sigma_z", "REAL"),
            ("arquivo_rinex", "TEXT"),
            ("arquivo_resultado_ppp", "TEXT"),
            ("status_ponto", "TEXT DEFAULT 'BRUTO'"),
            ("ponto_base_id", "INTEGER"),
            ("metodo_posicionamento", "TEXT DEFAULT 'PG1'"),
            ("arquivo_origem", "TEXT"),
            ("ignorar_poligono", "INTEGER DEFAULT 0"),
            ("origem_homologada", "INTEGER DEFAULT 0"),
            ("confrontante_id", "INTEGER"),
            ("ponto_vizinho", "INTEGER DEFAULT 0"),
            ("dados_vizinho_json", "TEXT"),
            ("sequencia_travada_id", "TEXT"),
            ("camada_ciclo_vida", "TEXT DEFAULT 'CAMPO'"),
            ("n_corrigido", "REAL"),
            ("e_corrigido", "REAL"),
            ("fuso_utm", "INTEGER DEFAULT 22"),
            ("hemisferio", "TEXT DEFAULT 'S'"),
            ("delta_n", "REAL"),
            ("delta_e", "REAL"),
            ("delta_h", "REAL"),
            ("delta_3d", "REAL"),
            ("codigo_sigef", "TEXT"),
            ("ponto_origem_id", "INTEGER")
        ]
        
        cursor.execute("PRAGMA table_info(pontos)")
        colunas_existentes = {row[1] for row in cursor.fetchall()}
        
        for col, tipo in colunas_novas:
            if col not in colunas_existentes:
                try:
                    cursor.execute(f"ALTER TABLE pontos ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em pontos: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col}: {ex_mig}")
                    
        # Inicializa o nome_original para registros antigos que agora possuem a coluna nome_original
        try:
            cursor.execute("UPDATE pontos SET nome_original = nome_vertice WHERE nome_original IS NULL")
            logger.info("Valores de nome_original inicializados com sucesso na tabela pontos.")
        except Exception as ex_init:
            logger.warning(f"Erro ao inicializar nome_original na tabela pontos: {ex_init}")

        # Inicializa a camada_ciclo_vida e coordenadas UTM para registros legados
        try:
            cursor.execute("""
            UPDATE pontos 
            SET camada_ciclo_vida = CASE
                WHEN ponto_vizinho = 1 THEN 'VIZINHO'
                WHEN origem_homologada = 1 THEN 'HOMOLOGADO'
                WHEN matricula_id IS NOT NULL AND (ignorar_poligono IS NULL OR ignorar_poligono = 0) AND tipo_ponto != 'B' THEN 'PERIMETRO'
                ELSE 'CAMPO'
            END
            WHERE camada_ciclo_vida IS NULL;
            """)
            
            # Se n_corrigido / e_corrigido estiverem nulos mas houver n_original / e_original, inicializa-os
            cursor.execute("""
            UPDATE pontos 
            SET n_corrigido = n_original, e_corrigido = e_original, alt_corrigido = alt_original
            WHERE n_corrigido IS NULL AND n_original IS NOT NULL;
            """)
            logger.info("Ciclo de vida e coordenadas canônicas inicializados com sucesso na tabela pontos.")
        except Exception as ex_ciclo:
            logger.warning(f"Erro ao inicializar ciclo de vida na tabela pontos: {ex_ciclo}")

        # Cria o trigger que garante nome_original = nome_vertice no insert
        try:
            cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_pontos_nome_original 
            AFTER INSERT ON pontos 
            FOR EACH ROW 
            WHEN NEW.nome_original IS NULL
            BEGIN
                UPDATE pontos SET nome_original = NEW.nome_vertice WHERE id = NEW.id;
            END;
            """)
            logger.info("Trigger trg_pontos_nome_original verificado/criado com sucesso.")
        except Exception as ex_trg:
            logger.warning(f"Erro ao criar trigger trg_pontos_nome_original: {ex_trg}")

        # Cria índices de performance para consultas de ciclo de vida e coordenadas
        try:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_pontos_levantamento_camada ON pontos (levantamento_id, camada_ciclo_vida);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_pontos_matricula_ordem ON pontos (matricula_id, ordem_caminhamento) WHERE matricula_id IS NOT NULL;")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_pontos_origem_ref ON pontos (ponto_origem_id) WHERE ponto_origem_id IS NOT NULL;")
            logger.info("Índices de ciclo de vida criados com sucesso na tabela pontos.")
        except Exception as ex_idx:
            logger.warning(f"Erro ao criar índices de ciclo de vida na tabela pontos: {ex_idx}")
        
        # Migração dinâmica para a tabela propriedades (codigo_ccir)
        colunas_propriedades = [
            ("codigo_ccir", "TEXT"),
            ("caminho_arquivo_car", "TEXT"),
            ("caminho_arquivo_ccir", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(propriedades)")
        colunas_propriedades_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_propriedades:
            if col not in colunas_propriedades_existentes:
                try:
                    cursor.execute(f"ALTER TABLE propriedades ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em propriedades: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em propriedades: {ex_mig}")
        # Migração dinâmica para a tabela profissionais
        colunas_profissionais = [
            ("endereco", "TEXT"),
            ("nacionalidade", "TEXT DEFAULT 'brasileiro(a)'"),
            ("formacao", "TEXT"),
            ("cpf", "TEXT"),
            ("rg", "TEXT"),
            ("conselho", "TEXT"),
            ("endereco_residencial", "TEXT"),
            ("telefone", "TEXT"),
            ("email", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(profissionais)")
        colunas_profissionais_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_profissionais:
            if col not in colunas_profissionais_existentes:
                try:
                    cursor.execute(f"ALTER TABLE profissionais ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em profissionais: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em profissionais: {ex_mig}")

        # Migração dinâmica para a tabela levantamentos
        colunas_levantamentos = [
            ("numero_trt", "TEXT"),
            ("data_trt", "TEXT"),
            ("codigo_compartilhamento", "TEXT"),
            ("compartilhamento_expira_em", "TEXT"),
            ("compartilhamento_pin_hash", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(levantamentos)")
        colunas_levantamentos_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_levantamentos:
            if col not in colunas_levantamentos_existentes:
                try:
                    cursor.execute(f"ALTER TABLE levantamentos ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em levantamentos: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em levantamentos: {ex_mig}")

        try:
            cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_levantamentos_codigo_comp ON levantamentos (codigo_compartilhamento) WHERE codigo_compartilhamento IS NOT NULL")
        except Exception as ex_idx:
            logger.warning(f"Aviso ao criar índice único em codigo_compartilhamento: {ex_idx}")

        # Migração dinâmica para a tabela propriedades
        colunas_propriedades = [
            ("cns_ri", "TEXT"),
            ("oficio_ri", "TEXT"),
        ]
        cursor.execute("PRAGMA table_info(propriedades)")
        colunas_prop_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_propriedades:
            if col not in colunas_prop_existentes:
                try:
                    cursor.execute(f"ALTER TABLE propriedades ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em propriedades: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em propriedades: {ex_mig}")

        # Migração da tabela municipio_cartorios v1 (1:1 por municipio/uf) para N:M (municipio, uf, cns)
        try:
            cursor.execute("PRAGMA table_info(municipio_cartorios)")
            cols_mc = {row[1] for row in cursor.fetchall()}
            if cols_mc and "cns" not in cols_mc:
                cursor.execute("ALTER TABLE municipio_cartorios RENAME TO municipio_cartorios_legacy")
                cursor.execute("""
                    CREATE TABLE municipio_cartorios (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        municipio TEXT NOT NULL COLLATE NOCASE,
                        uf TEXT NOT NULL,
                        cns TEXT NOT NULL DEFAULT '',
                        oficio TEXT NOT NULL DEFAULT '',
                        cartorio TEXT NOT NULL DEFAULT '',
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE (municipio, uf, cns)
                    )
                """)
                cursor.execute("""
                    INSERT OR IGNORE INTO municipio_cartorios (municipio, uf, cns, oficio, cartorio, updated_at)
                    SELECT TRIM(municipio), UPPER(TRIM(uf)), '', COALESCE(cartorio, ''), COALESCE(cartorio, ''), updated_at
                    FROM municipio_cartorios_legacy
                """)
                cursor.execute("DROP TABLE municipio_cartorios_legacy")
                logger.info("Tabela municipio_cartorios migrada para suporte a múltiplos RIs por município.")
        except Exception as ex_mc:
            logger.warning(f"Aviso na migração de municipio_cartorios: {ex_mc}")

        # Seed idempotente dos 399 municípios oficiais do Paraná
        try:
            cursor.execute("SELECT COUNT(*) FROM municipios WHERE uf = 'PR'")
            qtd_pr = (cursor.fetchone() or [0])[0]
            if qtd_pr < len(MUNICIPIOS_PARANA):
                cursor.executemany(
                    "INSERT OR IGNORE INTO municipios (nome, uf) VALUES (?, 'PR')",
                    [(nome,) for nome in MUNICIPIOS_PARANA],
                )
        except Exception as ex_mun:
            logger.warning(f"Aviso no seed dos municípios do Paraná: {ex_mun}")

        # Migração dinâmica para a tabela clientes
        colunas_clientes = [
            ("senha_gov", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(clientes)")
        colunas_clientes_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_clientes:
            if col not in colunas_clientes_existentes:
                try:
                    cursor.execute(f"ALTER TABLE clientes ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em clientes: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em clientes: {ex_mig}")

        # Migração dinâmica para a tabela confrontantes

        colunas_confrontantes = [
            # Colunas adicionadas ao esquema v2 (bancos legados não as têm → migração automática)
            ("nome", "TEXT"),
            ("cpf_cnpj", "TEXT"),
            ("pessoa_id", "INTEGER"),
            ("rg", "TEXT"),
            ("nacionalidade", "TEXT DEFAULT 'brasileiro(a)'"),
            ("profissao", "TEXT"),
            ("estado_civil", "TEXT"),
            ("regime_bens", "TEXT"),
            ("endereco_completo", "TEXT"),
            ("nome_conjuge", "TEXT"),
            ("cpf_conjuge", "TEXT"),
            ("rg_conjuge", "TEXT"),
            ("matricula_imovel", "TEXT"),
            ("lote", "TEXT"),
            ("cns_confrontante", "TEXT"),
            ("caminho_matricula_pdf", "TEXT"),
            ("nome_propriedade", "TEXT"),
            ("codigo_incra_imovel", "TEXT"),
            ("poligono_wkt", "TEXT"),
            ("confrontacoes_json", "TEXT"),
            ("coproprietarios_json", "TEXT"),
            # Quem criou o registro: 'sigef' (importação de vizinho), 'manual' (formulário), 'auto' (criado ao
            # editar vértice/CAD) ou NULL (legado). Só 'sigef' é removido em massa ao limpar os vizinhos.
            ("origem", "TEXT"),
            # Representante legal (PJ) em JSON, se o titular assina e se o cônjuge assina na separação total (1 = sim)
            ("representante_json", "TEXT"),
            ("titular_assina", "INTEGER DEFAULT 1"),
            ("conjuge_assina", "INTEGER DEFAULT 1")
        ]
        cursor.execute("PRAGMA table_info(confrontantes)")
        colunas_confrontantes_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_confrontantes:
            if col not in colunas_confrontantes_existentes:
                try:
                    cursor.execute(f"ALTER TABLE confrontantes ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em confrontantes: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em confrontantes: {ex_mig}")

        # Migração: escolha de quem assina a anuência entre os coproprietários
        cursor.execute("PRAGMA table_info(confrontante_coproprietarios)")
        cols_coprop_existentes = {row[1] for row in cursor.fetchall()}
        for col_cp, tipo_cp in [("assina", "INTEGER DEFAULT 1"), ("conjuge_assina", "INTEGER DEFAULT 1")]:
            if col_cp not in cols_coprop_existentes:
                try:
                    cursor.execute(f"ALTER TABLE confrontante_coproprietarios ADD COLUMN {col_cp} {tipo_cp}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração para coluna {col_cp} em confrontante_coproprietarios: {ex_mig}")

        # Migração dinâmica para a tabela matriculas
        colunas_matriculas = [
            ("desenho_id", "INTEGER"),
            ("ccir", "TEXT"),
            ("cri_comarca", "TEXT"),
            ("cri_circunscricao", "TEXT"),
            ("livro_registro", "TEXT"),
            ("folha_registro", "TEXT"),
            ("valor_itr", "REAL"),
            ("denominacao", "TEXT"),
            ("georreferenciamento", "TEXT"),
            ("caminho_arquivo_pdf", "TEXT"),
            ("caminho_arquivo_pdf_limpo", "TEXT"),
            ("caminho_arquivo_memorial_sigef", "TEXT"),
            ("caminho_arquivo_mapa_sigef", "TEXT"),
            ("matricula_origem_desenho_id", "INTEGER"),
            ("area_sigef_ha", "REAL"),
            ("cnm", "TEXT"),
            ("municipio_localizacao", "TEXT"),
            ("uf_localizacao", "TEXT"),
            ("data_abertura", "TEXT"),
            ("data_emissao_certidao", "TEXT"),
            ("tipo_certidao", "TEXT"),
            ("onus_ativos", "TEXT"),
            ("reserva_legal_ha", "REAL"),
            ("confrontantes_estruturados", "TEXT"),
        ]
        cursor.execute("PRAGMA table_info(matriculas)")
        colunas_matriculas_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_matriculas:
            if col not in colunas_matriculas_existentes:
                try:
                    cursor.execute(f"ALTER TABLE matriculas ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em matriculas: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em matriculas: {ex_mig}")
        
        try:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_matriculas_origem_desenho ON matriculas (matricula_origem_desenho_id)")
        except Exception:
            pass

        # Desfaz vínculos de desenho que apontam para matrícula inexistente ou para si mesma
        try:
            cursor.execute("""
                UPDATE matriculas SET matricula_origem_desenho_id = NULL
                WHERE matricula_origem_desenho_id IS NOT NULL
                  AND (matricula_origem_desenho_id = id
                       OR matricula_origem_desenho_id NOT IN (SELECT id FROM matriculas))
            """)
            if cursor.rowcount:
                logger.info(f"[MIGRAÇÃO] {cursor.rowcount} vínculo(s) de desenho órfão(s) removido(s) em matriculas.")
        except Exception as ex_orfaos:
            logger.warning(f"Aviso ao limpar vínculos de desenho órfãos em matriculas: {ex_orfaos}")

        # Migração dinâmica para a tabela clientes
        colunas_clientes = [
            ("profissional_id", "INTEGER"),
            ("sexo", "TEXT DEFAULT 'M'"),
            ("data_nascimento_fundacao", "DATE")
        ]
        cursor.execute("PRAGMA table_info(clientes)")
        colunas_clientes_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_clientes:
            if col not in colunas_clientes_existentes:
                try:
                    cursor.execute(f"ALTER TABLE clientes ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em clientes: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em clientes: {ex_mig}")
        
        # Migração dinâmica para a tabela banco_pontos
        colunas_banco_pontos = [
            ("norte", "REAL"),
            ("este", "REAL"),
            ("altitude", "REAL"),
            ("lat", "REAL"),
            ("lon", "REAL"),
            ("sigma_n", "REAL"),
            ("sigma_e", "REAL"),
            ("sigma_z", "REAL"),
            ("metodo_posicionamento", "TEXT"),
            ("tipo_limite", "TEXT"),
            ("cns_confrontante", "TEXT"),
            ("matricula_confrontante", "TEXT"),
            ("confrontante_descritivo", "TEXT"),
            ("matricula_id", "INTEGER"),
            ("planilha_origem", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(banco_pontos)")
        colunas_banco_pontos_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_banco_pontos:
            if col not in colunas_banco_pontos_existentes:
                try:
                    cursor.execute(f"ALTER TABLE banco_pontos ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em banco_pontos: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em banco_pontos: {ex_mig}")

        # Migração dinâmica para a tabela segmentos
        colunas_segmentos = [
            ("origem_homologada", "INTEGER DEFAULT 0"),
            ("anuencia_assinada", "INTEGER DEFAULT 0")
        ]
        cursor.execute("PRAGMA table_info(segmentos)")
        colunas_segmentos_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_segmentos:
            if col not in colunas_segmentos_existentes:
                try:
                    cursor.execute(f"ALTER TABLE segmentos ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em segmentos: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em segmentos: {ex_mig}")

        # Migração dinâmica para a tabela pessoas (Campos PF/PJ, Qualificação Civil e CNH)
        colunas_pessoas = [
            ("tipo_pessoa", "TEXT DEFAULT 'PF'"),
            ("razao_social", "TEXT"),
            ("nome_fantasia", "TEXT"),
            ("inscricao_estadual", "TEXT"),
            ("inscricao_municipal", "TEXT"),
            ("representante_legal_id", "INTEGER"),
            ("cnh_numero", "TEXT"),
            ("cnh_categoria", "TEXT"),
            ("cnh_validade", "TEXT"),
            ("cnh_orgao_uf", "TEXT"),
            ("rg_orgao", "TEXT"),
            ("rg_uf", "TEXT"),
            ("naturalidade", "TEXT"),
            ("certidao_casamento_matricula", "TEXT"),
            ("rg_orgao_conjuge", "TEXT"),
            ("rg_uf_conjuge", "TEXT"),
            ("data_casamento", "TEXT"),
            ("cartorio_casamento", "TEXT"),
            ("livro_casamento", "TEXT"),
            ("folha_casamento", "TEXT"),
            ("termo_casamento", "TEXT"),
            ("bairro", "TEXT"),
            ("endereco_sem_numero", "TEXT"),
            ("numero_endereco", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(pessoas)")
        colunas_pessoas_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_pessoas:
            if col not in colunas_pessoas_existentes:
                try:
                    cursor.execute(f"ALTER TABLE pessoas ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em pessoas: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em pessoas: {ex_mig}")

        # Migração dinâmica para a tabela clientes (Espelhamento defensivo)
        colunas_clientes = [
            ("cnh_numero", "TEXT"),
            ("cnh_categoria", "TEXT"),
            ("cnh_validade", "TEXT"),
            ("cnh_orgao_uf", "TEXT"),
            ("rg_orgao", "TEXT"),
            ("rg_uf", "TEXT"),
            ("naturalidade", "TEXT"),
            ("certidao_casamento_matricula", "TEXT"),
            ("bairro", "TEXT")
        ]
        cursor.execute("PRAGMA table_info(clientes)")
        colunas_clientes_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_clientes:
            if col not in colunas_clientes_existentes:
                try:
                    cursor.execute(f"ALTER TABLE clientes ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em clientes: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração automática para coluna {col} em clientes: {ex_mig}")

        # Criação das tabelas de documentos e auditoria de acesso se ausentes em bancos legados
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cliente_acesso_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_cliente INTEGER NOT NULL,
                tipo_dado TEXT NOT NULL,
                acao TEXT NOT NULL,
                usuario TEXT DEFAULT 'Operador Local',
                ip_origem TEXT,
                data_acesso TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (id_cliente) REFERENCES clientes(id) ON DELETE CASCADE
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cliente_documentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pessoa_id INTEGER NOT NULL,
                tipo_documento TEXT NOT NULL,
                numero TEXT NOT NULL,
                orgao_emissor TEXT,
                uf_emissor TEXT,
                categoria_cnh TEXT,
                data_emissao DATE,
                data_validade DATE,
                observacoes TEXT,
                arquivo_path TEXT,
                arquivo_nome TEXT,
                tamanho_bytes INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE CASCADE
            );
        """)

        # Migração dinâmica de colunas de anexo em cliente_documentos
        colunas_docs = [
            ("arquivo_path", "TEXT"),
            ("arquivo_nome", "TEXT"),
            ("tamanho_bytes", "INTEGER")
        ]
        cursor.execute("PRAGMA table_info(cliente_documentos)")
        colunas_docs_existentes = {row[1] for row in cursor.fetchall()}
        for col, tipo in colunas_docs:
            if col not in colunas_docs_existentes:
                try:
                    cursor.execute(f"ALTER TABLE cliente_documentos ADD COLUMN {col} {tipo}")
                    logger.info(f"Coluna migrada com sucesso em cliente_documentos: {col}")
                except Exception as ex_mig:
                    logger.warning(f"Aviso de migração para coluna {col} em cliente_documentos: {ex_mig}")

        conn.commit()
        # Executa migração de restrição única composto em pontos se necessário
        migrar_restricao_unicidade_pontos(conn)
        # Executa migração de suporte ao status ARQUIVADO na tabela levantamentos se necessário
        migrar_status_arquivado_levantamentos(conn)
        # Executa migração de unicidade de banco_pontos por planilha se necessário
        migrar_restricao_unicidade_banco_pontos(conn)
        # BUGFIX: remove NOT NULL de pessoas.cpf_cnpj (confrontantes sem CPF/CNPJ
        # conhecido não conseguiam ser cadastrados — todo INSERT em pessoas falhava
        # com "NOT NULL constraint failed: pessoas.cpf_cnpj")
        migrar_cpf_cnpj_opcional_pessoas(conn)
        # Migração de retrocompatibilidade para RG e Senha GOV criptografada
        migrar_retrocompatibilidade_documentos_e_senhas(conn)
        # Executa migração de unicidade de cliente por propriedade se necessário
        migrar_restricao_unicidade_propriedade_clientes(conn)
        # Executa migração de índices de alta performance e saneamento de clientes
        migrar_indices_e_sanitizacao_clientes(conn)
        # Executa migração para tornar profissional_id opcional em clientes
        migrar_profissional_id_opcional_clientes(conn)
        # Executa migração para tornar matricula_id opcional em segmentos
        migrar_matricula_id_opcional_segmentos(conn)
        # Índices de integridade/performance, origem dos confrontantes e backfill de nome (idempotente).
        # Depois das reconstruções de tabela (que apagam índices) e antes dos triggers de sincronização.
        migrar_integridade_confrontantes_e_indices(conn)
        # Migração da entidade de primeira classe `desenhos` e `desenho_id` (simétrica, substituindo matricula_origem_desenho_id)
        migrar_entidade_desenhos(conn)
        # Consolida valores legados (sigma_lat/lon/alt -> sigma_n/e/z e status_correcao -> status_ponto) e remove colunas duplicadas
        migrar_remover_colunas_duplicadas_pontos(conn)
        # Deve ser a última: recria colunas/triggers de sincronização que as reconstruções de tabela acima possam ter removido
        migrar_sincronizacao_updated_at_e_lapides(conn)
    except Exception as e:
        logger.error(f"Erro ao criar tabelas ou executar migrações: {e}")
        raise e

def migrar_restricao_unicidade_propriedade_clientes(conn):
    """
    Garante a restrição de unicidade UNIQUE(propriedade_id, cliente_id)
    na tabela propriedade_clientes, limpando registros duplicados caso existam.
    """
    cursor = conn.cursor()
    try:
        # 1. Remove duplicatas pré-existentes caso haja, preservando o registro mais recente
        cursor.execute("""
            DELETE FROM propriedade_clientes 
            WHERE id NOT IN (
                SELECT MAX(id) FROM propriedade_clientes GROUP BY propriedade_id, cliente_id
            )
        """)
        
        # 2. Cria o índice único
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_propriedade_cliente 
            ON propriedade_clientes(propriedade_id, cliente_id)
        """)
        conn.commit()
    except Exception as e:
        logger.warning(f"Aviso ao aplicar unicidade em propriedade_clientes: {e}")

def migrar_cpf_cnpj_opcional_pessoas(conn):
    """
    BUGFIX: a tabela 'pessoas' foi criada com 'cpf_cnpj TEXT UNIQUE NOT NULL'.
    Isso torna impossivel cadastrar um confrontante sem CPF/CNPJ conhecido.
    Esta migracao recria a tabela sem o NOT NULL, preservando todos os dados.
    """
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(pessoas)")
    colunas = cursor.fetchall()
    cpf_cnpj_not_null = False
    for col in colunas:
        # col: (cid, name, type, notnull, dflt_value, pk)
        if col[1] == "cpf_cnpj" and col[3] == 1:
            cpf_cnpj_not_null = True
            break

    if not cpf_cnpj_not_null:
        return  # já migrado ou banco novo criado sem essa restrição

    try:
        cursor.execute("BEGIN TRANSACTION;")
        cursor.execute("""
            CREATE TABLE pessoas_backup (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                cpf_cnpj TEXT UNIQUE,
                rg TEXT,
                nacionalidade TEXT,
                profissao TEXT,
                estado_civil TEXT,
                regime_bens TEXT,
                endereco_completo TEXT,
                nome_conjuge TEXT,
                cpf_conjuge TEXT,
                rg_conjuge TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cursor.execute("""
            INSERT INTO pessoas_backup (
                id, nome, cpf_cnpj, rg, nacionalidade, profissao, estado_civil,
                regime_bens, endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge, created_at
            )
            SELECT id, nome, cpf_cnpj, rg, nacionalidade, profissao, estado_civil,
                   regime_bens, endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge, created_at
            FROM pessoas;
        """)
        cursor.execute("DROP TABLE pessoas;")
        cursor.execute("ALTER TABLE pessoas_backup RENAME TO pessoas;")
        cursor.execute("COMMIT;")
        logger.info("[MIGRAÇÃO] Tabela 'pessoas' migrada com sucesso (cpf_cnpj agora é opcional).")
    except Exception as e:
        try:
            cursor.execute("ROLLBACK;")
        except Exception:
            pass
        logger.warning(f"Aviso de migração automática para pessoas.cpf_cnpj: {e}")

def migrar_restricao_unicidade_pontos(conn):
    """Garante a inserção da restrição UNIQUE composto na tabela pontos de forma segura e remove NOT NULL de matricula_id"""
    cursor = conn.cursor()
    
    # 1. Verifica se a coluna matricula_id é NOT NULL
    cursor.execute("PRAGMA table_info(pontos)")
    colunas = cursor.fetchall()
    matricula_is_not_null = False
    for col in colunas:
        if col[1] == 'matricula_id' and col[3] == 1:  # col[3] é notnull (1 se for NOT NULL)
            matricula_is_not_null = True
            break
            
    # 2. Verifica se já existe o índice composto de unicidade
    cursor.execute("PRAGMA index_list(pontos)")
    indexes = cursor.fetchall()
    
    indice_composto_presente = False
    for idx in indexes:
        idx_name = idx[1]
        cursor.execute(f"PRAGMA index_info({idx_name})")
        columns = {col[2] for col in cursor.fetchall()}
        if {'levantamento_id', 'matricula_id', 'nome_vertice', 'tipo_ponto'}.issubset(columns):
            indice_composto_presente = True
            break
            
    # Se ainda estiver como NOT NULL ou sem o índice composto, executa a migração
    if matricula_is_not_null or not indice_composto_presente:
        logger.info("[MIGRAÇÃO] Iniciando migração da tabela 'pontos' (removendo restrição NOT NULL de matricula_id e garantindo índice composto UNIQUE)...")
        try:
            cursor.execute("PRAGMA foreign_keys = OFF;")
            cursor.execute("BEGIN TRANSACTION;")
            
            # 1. Cria tabela temporária com a estrutura correta permitindo matricula_id nula
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS pontos_backup (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                levantamento_id INTEGER NOT NULL,
                matricula_id INTEGER,
                nome_vertice TEXT NOT NULL,       
                nome_original TEXT,
                tipo_ponto TEXT NOT NULL CHECK(tipo_ponto IN ('M','P','V','B')),
                lat REAL,
                lon REAL,
                alt REAL,
                ordem_caminhamento INTEGER,       
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                n_original REAL,
                e_original REAL,
                alt_original REAL,
                lat_corrigido REAL,
                lon_corrigido REAL,
                alt_corrigido REAL,
                sigma_n REAL,
                sigma_e REAL,
                sigma_z REAL,
                arquivo_rinex TEXT,
                arquivo_resultado_ppp TEXT,
                status_ponto TEXT DEFAULT 'BRUTO' CHECK(status_ponto IN ('BRUTO', 'CORRIGIDO')),
                ponto_base_id INTEGER,
                metodo_posicionamento TEXT DEFAULT 'PG1',
                arquivo_origem TEXT,
                ignorar_poligono INTEGER DEFAULT 0 CHECK(ignorar_poligono IN (0, 1)),
                origem_homologada INTEGER DEFAULT 0,
                confrontante_id INTEGER,
                ponto_vizinho INTEGER DEFAULT 0 CHECK(ponto_vizinho IN (0, 1)),
                dados_vizinho_json TEXT,
                sequencia_travada_id TEXT,
                FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
                FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE SET NULL,
                FOREIGN KEY (ponto_base_id) REFERENCES pontos(id) ON DELETE SET NULL,
                FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE SET NULL,
                UNIQUE(levantamento_id, matricula_id, nome_vertice, tipo_ponto)
            );
            """)
            
            # 2. Copia os dados existentes resolvendo potenciais conflitos via INSERT OR IGNORE
            cursor.execute("""
            INSERT OR IGNORE INTO pontos_backup (
                id, levantamento_id, matricula_id, nome_vertice, tipo_ponto, lat, lon, alt,
                ordem_caminhamento, created_at,
                n_original, e_original, alt_original, lat_corrigido, lon_corrigido, alt_corrigido,
                sigma_n, sigma_e, sigma_z, arquivo_rinex, arquivo_resultado_ppp, status_ponto, ponto_base_id, metodo_posicionamento,
                arquivo_origem, ignorar_poligono, origem_homologada, confrontante_id, ponto_vizinho, dados_vizinho_json, sequencia_travada_id
            )
            SELECT id, levantamento_id, matricula_id, nome_vertice, tipo_ponto, lat, lon, alt,
                   ordem_caminhamento, created_at,
                   n_original, e_original, alt_original, lat_corrigido, lon_corrigido, alt_corrigido,
                   sigma_n, sigma_e, sigma_z, arquivo_rinex, arquivo_resultado_ppp, status_ponto, ponto_base_id, metodo_posicionamento,
                   arquivo_origem, ignorar_poligono,
                   (CASE WHEN colunas_existentes_original.contem_orig = 1 THEN origem_homologada ELSE 0 END),
                   (CASE WHEN colunas_existentes_original.contem_conf = 1 THEN confrontante_id ELSE NULL END),
                   (CASE WHEN colunas_existentes_original.contem_viz = 1 THEN ponto_vizinho ELSE 0 END),
                   (CASE WHEN colunas_existentes_original.contem_json = 1 THEN dados_vizinho_json ELSE NULL END),
                   (CASE WHEN colunas_existentes_original.contem_seq = 1 THEN sequencia_travada_id ELSE NULL END)
            FROM (
               SELECT p.*, 
                      (SELECT 1 FROM pragma_table_info('pontos') WHERE name='origem_homologada') as contem_orig,
                      (SELECT 1 FROM pragma_table_info('pontos') WHERE name='confrontante_id') as contem_conf,
                      (SELECT 1 FROM pragma_table_info('pontos') WHERE name='ponto_vizinho') as contem_viz,
                      (SELECT 1 FROM pragma_table_info('pontos') WHERE name='dados_vizinho_json') as contem_json,
                      (SELECT 1 FROM pragma_table_info('pontos') WHERE name='sequencia_travada_id') as contem_seq
               FROM pontos p
            ) as colunas_existentes_original;
            """)
            
            # 3. Elimina a tabela antiga
            cursor.execute("DROP TABLE pontos;")
            
            # 4. Renomeia a tabela nova
            cursor.execute("ALTER TABLE pontos_backup RENAME TO pontos;")
            
            cursor.execute("COMMIT;")
            logger.info("[MIGRAÇÃO] Tabela 'pontos' migrada com sucesso (matricula_id agora é opcional).")
        except Exception as e:
            try:
                cursor.execute("ROLLBACK;")
            except Exception:
                pass
            logger.error(f"[MIGRAÇÃO] Falha crítica ao migrar tabela pontos: {e}")
            raise e
        finally:
            try:
                cursor.execute("PRAGMA foreign_keys = ON;")
            except Exception:
                pass

def migrar_status_arquivado_levantamentos(conn):
    """Garante que a constraint CHECK da tabela levantamentos inclua 'ARQUIVADO'"""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='levantamentos'")
    row = cursor.fetchone()
    if not row:
        return
    
    sql = row[0]
    # Se não contiver 'ARQUIVADO' na constraint CHECK, precisamos migrar
    if "ARQUIVADO" not in sql:
        logger.info("[MIGRAÇÃO] Iniciando migração da tabela 'levantamentos' para suportar status 'ARQUIVADO'...")
        try:
            cursor.execute("PRAGMA foreign_keys = OFF;")
            cursor.execute("BEGIN TRANSACTION;")
            
            # 1. Cria tabela temporária
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS levantamentos_backup (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                propriedade_id INTEGER NOT NULL,
                profissional_id INTEGER NOT NULL,
                data_inicio DATE NOT NULL,
                pasta_projeto TEXT,
                status TEXT DEFAULT 'EM_ANDAMENTO' CHECK(status IN ('EM_ANDAMENTO', 'CONCLUIDO', 'ARQUIVADO')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE,
                FOREIGN KEY (profissional_id) REFERENCES profissionais(id) ON DELETE CASCADE
            );
            """)
            
            # 2. Copia os dados
            cursor.execute("""
            INSERT INTO levantamentos_backup (id, propriedade_id, profissional_id, data_inicio, pasta_projeto, status, created_at)
            SELECT id, propriedade_id, profissional_id, data_inicio, pasta_projeto, status, created_at
            FROM levantamentos;
            """)
            
            # 3. Elimina a tabela antiga
            cursor.execute("DROP TABLE levantamentos;")
            
            # 4. Renomeia a tabela nova
            cursor.execute("ALTER TABLE levantamentos_backup RENAME TO levantamentos;")
            
            cursor.execute("COMMIT;")
            logger.info("[MIGRAÇÃO] Tabela 'levantamentos' migrada com sucesso (suporte a status 'ARQUIVADO' ativado).")
        except Exception as e:
            try:
                cursor.execute("ROLLBACK;")
            except Exception:
                pass
            logger.error(f"[MIGRAÇÃO] Falha crítica ao migrar tabela levantamentos: {e}")
            raise e
        finally:
            try:
                cursor.execute("PRAGMA foreign_keys = ON;")
            except Exception:
                pass

def migrar_restricao_unicidade_banco_pontos(conn):
    """Garante a migração da tabela banco_pontos para usar UNIQUE(levantamento_id, planilha_origem, codigo_completo) em vez de UNIQUE(codigo_completo)"""
    cursor = conn.cursor()
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='banco_pontos'")
    row = cursor.fetchone()
    if not row:
        return
        
    sql = row[0]
    # Se contiver 'codigo_completo TEXT UNIQUE' ou não contiver a restrição composta de planilha_origem
    if "codigo_completo TEXT UNIQUE" in sql or "UNIQUE(levantamento_id, planilha_origem, codigo_completo)" not in sql:
        logger.info("[MIGRAÇÃO] Iniciando migração da tabela 'banco_pontos' para suportar unicidade composta por planilha...")
        try:
            cursor.execute("PRAGMA foreign_keys = OFF;")
            cursor.execute("BEGIN TRANSACTION;")
            
            # 1. Cria tabela temporária com a estrutura correta e sem a restrição UNIQUE global no codigo_completo
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS banco_pontos_backup (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profissional_id INTEGER NOT NULL,
                levantamento_id INTEGER,
                matricula_id INTEGER,
                tipo_ponto TEXT NOT NULL CHECK(tipo_ponto IN ('M', 'P', 'V', 'B')),
                numero INTEGER NOT NULL,
                codigo_completo TEXT NOT NULL,
                norte REAL,
                este REAL,
                altitude REAL,
                lat REAL,
                lon REAL,
                sigma_n REAL,
                sigma_e REAL,
                sigma_z REAL,
                metodo_posicionamento TEXT,
                tipo_limite TEXT,
                cns_confrontante TEXT,
                matricula_confrontante TEXT,
                confrontante_descritivo TEXT,
                planilha_origem TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (profissional_id) REFERENCES profissionais(id) ON DELETE CASCADE,
                FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE SET NULL,
                FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE,
                UNIQUE(levantamento_id, planilha_origem, codigo_completo)
            );
            """)
            
            # 2. Copia os dados existentes resolvendo potenciais conflitos
            cursor.execute("""
            INSERT OR IGNORE INTO banco_pontos_backup (
                id, profissional_id, levantamento_id, matricula_id, tipo_ponto, numero, codigo_completo,
                norte, este, altitude, lat, lon, sigma_n, sigma_e, sigma_z,
                metodo_posicionamento, tipo_limite, cns_confrontante, matricula_confrontante, confrontante_descritivo,
                planilha_origem, created_at
            )
            SELECT id, profissional_id, levantamento_id, matricula_id, tipo_ponto, numero, codigo_completo,
                   norte, este, altitude, lat, lon, sigma_n, sigma_e, sigma_z,
                   metodo_posicionamento, tipo_limite, cns_confrontante, matricula_confrontante, confrontante_descritivo,
                   planilha_origem, created_at
            FROM banco_pontos;
            """)
            
            # 3. Elimina a tabela antiga
            cursor.execute("DROP TABLE banco_pontos;")
            
            # 4. Renomeia a tabela nova
            cursor.execute("ALTER TABLE banco_pontos_backup RENAME TO banco_pontos;")
            
            cursor.execute("COMMIT;")
            logger.info("[MIGRAÇÃO] Tabela 'banco_pontos' migrada com sucesso para unicidade composta por planilha.")
        except Exception as e:
            try:
                cursor.execute("ROLLBACK;")
            except Exception:
                pass
            logger.error(f"[MIGRAÇÃO] Falha crítica ao migrar tabela banco_pontos: {e}")
            raise e
        finally:
            try:
                cursor.execute("PRAGMA foreign_keys = ON;")
            except Exception:
                pass

    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE pontos 
            SET status_ponto = 'CORRIGIDO' 
            WHERE ponto_vizinho = 1 OR tipo_ponto = 'V';
        """)
        conn.commit()
    except Exception as e_sync:
        logger.warning(f"Aviso ao sincronizar status dos pontos de vizinhos no init_db: {e_sync}")

def migrar_retrocompatibilidade_documentos_e_senhas(conn):
    """
    Migra dados legados sem perda:
    1. RGs gravados em 'pessoas.rg' são sincronizados na tabela 'cliente_documentos'.
    2. Senhas GOV em texto puro existentes em 'clientes.senha_gov' são criptografadas em repouso.
    """
    try:
        from services.seguranca.crypto_service import (
            encrypt_sensitive_data, decrypt_sensitive_data, precisa_recifrar, esta_cifrado, aesgcm_disponivel
        )
        cursor = conn.cursor()

        # 1. Criptografia em repouso das senhas GOV: texto puro e formato legado (ENC:G4G2) vão para AES-GCM
        #    (ENC:G4G3). Idempotente. Se a chave não abrir o legado, o valor fica intacto em vez de se perder.
        cursor.execute("SELECT id, senha_gov FROM clientes WHERE senha_gov IS NOT NULL AND senha_gov != ''")
        rows_senhas = cursor.fetchall()
        for cid, senha in rows_senhas:
            if not precisa_recifrar(senha):
                continue
            if esta_cifrado(senha) and not aesgcm_disponivel():
                continue  # sem a biblioteca não há formato melhor para onde migrar
            try:
                plana = decrypt_sensitive_data(senha)
                if plana is None:
                    logger.warning(f"Senha GOV do cliente ID {cid} não pôde ser lida com a chave atual; mantida como está.")
                    continue
                cifrado = encrypt_sensitive_data(plana)
                cursor.execute("UPDATE clientes SET senha_gov = ? WHERE id = ?", (cifrado, cid))
            except Exception as ex_enc:
                logger.warning(f"Aviso ao migrar criptografia da senha_gov do cliente ID {cid}: {ex_enc}")

        # 2. Migração de RGs de 'pessoas.rg' para 'cliente_documentos'
        cursor.execute("""
            SELECT p.id, p.rg 
            FROM pessoas p 
            WHERE p.rg IS NOT NULL AND TRIM(p.rg) != ''
        """)
        pessoas_com_rg = cursor.fetchall()
        for pid, rg_val in pessoas_com_rg:
            rg_limpo = str(rg_val).strip()
            if not rg_limpo:
                continue
            # Verifica se já existe documento RG cadastrado para essa pessoa
            cursor.execute("""
                SELECT id FROM cliente_documentos 
                WHERE pessoa_id = ? AND tipo_documento = 'RG'
            """, (pid,))
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO cliente_documentos (pessoa_id, tipo_documento, numero)
                    VALUES (?, 'RG', ?)
                """, (pid, rg_limpo))
                
        conn.commit()
    except Exception as e_mig:
        logger.warning(f"Aviso durante migração de documentos e senhas: {e_mig}")

def migrar_indices_e_sanitizacao_clientes(conn):
    """
    Garante a criação de índices secundários para alta performance no módulo de clientes
    e saneia registros legados em cliente_historico_logs com senhas em texto puro.
    """
    cursor = conn.cursor()
    try:
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_clientes_pessoa_id ON clientes(pessoa_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cliente_metadados_id ON cliente_metadados(id_cliente)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cliente_documentos_pessoa_id ON cliente_documentos(pessoa_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cliente_historico_id ON cliente_historico_logs(id_cliente)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_cliente_acesso_id ON cliente_acesso_logs(id_cliente)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_propriedade_clientes_cliente_id ON propriedade_clientes(cliente_id)")
        # Trilha de exclusões: sem FK de propósito, para sobreviver ao ON DELETE CASCADE de cliente_acesso_logs
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cliente_exclusoes_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                nome TEXT,
                documento_mascarado TEXT,
                usuario TEXT,
                qtd_acessos_sensiveis INTEGER DEFAULT 0,
                qtd_propriedades_desvinculadas INTEGER DEFAULT 0,
                data_exclusao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Saneamento de segurança: mascara qualquer senha que possa ter sido salva em texto puro em logs legados
        cursor.execute("""
            UPDATE cliente_historico_logs
            SET valor_antigo = '[CONFIDENCIAL]', valor_novo = '[ALTERADA]'
            WHERE campo_alterado = 'senha_gov' 
              AND (valor_novo NOT IN ('[ALTERADA]', '[REMOVIDA]', '[CONFIDENCIAL]') 
                   OR valor_antigo NOT IN ('[CONFIDENCIAL]', '[VAZIO]'))
        """)
        conn.commit()
        logger.info("[MIGRAÇÃO] Índices secundários de clientes verificados/criados com sucesso.")
    except Exception as e:
        logger.warning(f"Aviso ao migrar índices de clientes e sanear histórico: {e}")

def migrar_profissional_id_opcional_clientes(conn):
    """
    Remove a restrição NOT NULL da coluna profissional_id na tabela clientes
    de forma segura e retrocompatível, alinhando com o schema oficial v2.
    """
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA table_info(clientes)")
        colunas = cursor.fetchall()
        prof_is_not_null = False
        for col in colunas:
            if col[1] == 'profissional_id' and col[3] == 1:
                prof_is_not_null = True
                break

        if not prof_is_not_null:
            return

        logger.info("[MIGRAÇÃO] Removendo restrição NOT NULL de clientes.profissional_id...")

        cols_nomes = [col[1] for col in colunas]

        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("BEGIN TRANSACTION;")

        cursor.execute("""
            CREATE TABLE clientes_novo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pessoa_id INTEGER NOT NULL,
                profissional_id INTEGER,
                data_nascimento_fundacao DATE,
                email TEXT,
                telefone TEXT,
                cidade TEXT,
                estado TEXT,
                cep TEXT,
                sexo TEXT DEFAULT 'M',
                senha_gov TEXT,
                cnh_numero TEXT,
                cnh_categoria TEXT,
                cnh_validade TEXT,
                cnh_orgao_uf TEXT,
                rg_orgao TEXT,
                rg_uf TEXT,
                naturalidade TEXT,
                certidao_casamento_matricula TEXT,
                bairro TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (pessoa_id) REFERENCES pessoas(id) ON DELETE CASCADE,
                FOREIGN KEY (profissional_id) REFERENCES profissionais(id) ON DELETE SET NULL
            );
        """)

        cursor.execute("PRAGMA table_info(clientes_novo)")
        cols_novo = {col[1] for col in cursor.fetchall()}
        cols_comuns = [c for c in cols_nomes if c in cols_novo]
        cols_comuns_str = ", ".join(cols_comuns)

        cursor.execute(f"""
            INSERT INTO clientes_novo ({cols_comuns_str})
            SELECT {cols_comuns_str} FROM clientes;
        """)

        cursor.execute("DROP TABLE clientes;")
        cursor.execute("ALTER TABLE clientes_novo RENAME TO clientes;")
        cursor.execute("COMMIT;")
        cursor.execute("PRAGMA foreign_keys = ON;")
        logger.info("[MIGRAÇÃO] Tabela 'clientes' migrada com sucesso (profissional_id agora é opcional).")
    except Exception as e:
        try:
            cursor.execute("ROLLBACK;")
        except Exception:
            pass
        logger.warning(f"Aviso de migração automática para clientes.profissional_id: {e}")

# Definição canônica das colunas de `segmentos` (matricula_id opcional). Colunas desconhecidas que existam
# na tabela antiga são preservadas ao final, com o tipo declarado originalmente.
_COLUNAS_SEGMENTOS = [
    ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"),
    ("levantamento_id", "INTEGER NOT NULL"),
    ("matricula_id", "INTEGER"),
    ("desenho_id", "INTEGER"),
    ("ponto_inicio_id", "INTEGER NOT NULL"),
    ("ponto_fim_id", "INTEGER NOT NULL"),
    ("confrontante_id", "INTEGER"),
    ("tipo_limite_sigef", "TEXT NOT NULL DEFAULT 'LA1'"),
    ("metodo_posicionamento_sigef", "TEXT NOT NULL DEFAULT 'PG1'"),
    ("origem_homologada", "INTEGER DEFAULT 0"),
    ("anuencia_assinada", "INTEGER DEFAULT 0"),
    ("created_at", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP"),
]

_FKS_SEGMENTOS = """
    FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
    FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE,
    FOREIGN KEY (ponto_inicio_id) REFERENCES pontos(id) ON DELETE CASCADE,
    FOREIGN KEY (ponto_fim_id) REFERENCES pontos(id) ON DELETE CASCADE,
    FOREIGN KEY (confrontante_id) REFERENCES confrontantes(id) ON DELETE SET NULL
"""


def migrar_matricula_id_opcional_segmentos(conn):
    """
    Remove a restrição NOT NULL da coluna matricula_id na tabela segmentos
    permitindo que segmentos lineares existam antes da vinculação à matrícula.

    A cópia preserva TODAS as colunas da tabela antiga (inclusive anuencia_assinada, origem_homologada e
    updated_at) e mantém as mesmas chaves estrangeiras do CREATE original (matricula_id ON DELETE CASCADE).
    """
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA table_info(segmentos)")
        colunas = cursor.fetchall()
        mat_is_not_null = False
        for col in colunas:
            if col[1] == 'matricula_id' and col[3] == 1:
                mat_is_not_null = True
                break

        if not mat_is_not_null:
            return

        logger.info("[MIGRAÇÃO] Removendo restrição NOT NULL de segmentos.matricula_id...")

        cols_antigas = {col[1]: (col[2] or "") for col in colunas}
        defs = list(_COLUNAS_SEGMENTOS)
        conhecidas = {nome for nome, _ in defs}
        for nome, tipo in cols_antigas.items():
            if nome not in conhecidas:
                defs.append((nome, tipo or "TEXT"))
        ddl_colunas = ",\n                ".join(f"{nome} {tipo}" for nome, tipo in defs)

        cols_comuns = [nome for nome, _ in defs if nome in cols_antigas]
        select_cols = []
        for nome in cols_comuns:
            if nome == "tipo_limite_sigef":
                select_cols.append("COALESCE(tipo_limite_sigef, 'LA1')")
            elif nome == "metodo_posicionamento_sigef":
                select_cols.append("COALESCE(metodo_posicionamento_sigef, 'PG1')")
            else:
                select_cols.append(nome)

        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("BEGIN TRANSACTION;")

        cursor.execute("DROP TABLE IF EXISTS segmentos_novo;")
        cursor.execute(f"""
            CREATE TABLE segmentos_novo (
                {ddl_colunas},
                {_FKS_SEGMENTOS.strip()}
            );
        """)

        cursor.execute(f"""
            INSERT INTO segmentos_novo ({", ".join(cols_comuns)})
            SELECT {", ".join(select_cols)} FROM segmentos;
        """)

        cursor.execute("DROP TABLE segmentos;")
        cursor.execute("ALTER TABLE segmentos_novo RENAME TO segmentos;")
        cursor.execute("COMMIT;")
        cursor.execute("PRAGMA foreign_keys = ON;")
        # DROP TABLE apaga os índices da tabela antiga
        _criar_indices_segmentos(cursor)
        conn.commit()
        logger.info("[MIGRAÇÃO] Tabela 'segmentos' migrada com sucesso (matricula_id agora é opcional).")
    except Exception as e:
        try:
            cursor.execute("ROLLBACK;")
        except Exception:
            pass
        logger.warning(f"Aviso de migração automática para segmentos.matricula_id: {e}")


def _criar_indices_segmentos(cursor):
    for nome, colunas in (
        ("idx_segmentos_lev_matricula", "levantamento_id, matricula_id"),
        ("idx_segmentos_confrontante", "confrontante_id"),
        ("idx_segmentos_ponto_inicio", "ponto_inicio_id"),
        ("idx_segmentos_ponto_fim", "ponto_fim_id"),
    ):
        cursor.execute(f"CREATE INDEX IF NOT EXISTS {nome} ON segmentos({colunas})")


def migrar_integridade_confrontantes_e_indices(conn):
    """
    Migração idempotente de integridade/performance da aba Peças de Cartório:
    - índices por expressão para busca de CPF/CNPJ normalizado (sem REPLACE sem índice);
    - índices de chaves estrangeiras de segmentos, confrontantes, coproprietários e anuências;
    - `confrontantes.origem` ('sigef' para o que a importação de vizinhos criou) e backfill de `nome`
      a partir da pessoa vinculada (dedupe e consultas passam a ter uma única fonte de nome).
    """
    from utils.validadores import sql_doc_normalizado

    cursor = conn.cursor()
    try:
        _criar_indices_segmentos(cursor)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_confrontantes_levantamento ON confrontantes(levantamento_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_confrontantes_pessoa ON confrontantes(pessoa_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_coprop_confrontante ON confrontante_coproprietarios(confrontante_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_coprop_pessoa ON confrontante_coproprietarios(pessoa_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usufruto_confrontante ON confrontante_envolvidos_usufruto(confrontante_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_usufruto_pessoa ON confrontante_envolvidos_usufruto(pessoa_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_anuencias_levantamento ON anuencias_confrontantes(levantamento_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_pontos_levantamento_confrontante ON pontos(levantamento_id, confrontante_id)")
        for tabela, nome_idx in (
            ("pessoas", "idx_pessoas_doc_norm"),
            ("confrontantes", "idx_confrontantes_doc_norm"),
            ("confrontante_coproprietarios", "idx_coprop_doc_norm"),
            ("confrontante_envolvidos_usufruto", "idx_usufruto_doc_norm"),
        ):
            cursor.execute(
                f"CREATE INDEX IF NOT EXISTS {nome_idx} ON {tabela}({sql_doc_normalizado('cpf_cnpj')}) "
                f"WHERE cpf_cnpj IS NOT NULL"
            )
    except Exception as e_idx:
        logger.warning(f"Aviso ao criar índices de integridade: {e_idx}")

    try:
        cursor.execute("PRAGMA table_info(confrontantes)")
        cols = {r[1] for r in cursor.fetchall()}
        if "origem" not in cols:
            cursor.execute("ALTER TABLE confrontantes ADD COLUMN origem TEXT")
        # Backfill: confrontante que só a importação de vizinhos cria (polígono/limites/pontos de vizinho)
        cursor.execute("""
            UPDATE confrontantes SET origem = 'sigef'
            WHERE origem IS NULL
              AND (poligono_wkt IS NOT NULL OR confrontacoes_json IS NOT NULL
                   OR EXISTS (SELECT 1 FROM pontos pv WHERE pv.confrontante_id = confrontantes.id AND pv.ponto_vizinho = 1))
        """)
        # Backfill de nome: uma única precedência (c.nome, senão a pessoa vinculada)
        cursor.execute("""
            UPDATE confrontantes
            SET nome = (SELECT p.nome FROM pessoas p WHERE p.id = confrontantes.pessoa_id)
            WHERE (nome IS NULL OR TRIM(nome) = '')
              AND pessoa_id IS NOT NULL
              AND EXISTS (SELECT 1 FROM pessoas p WHERE p.id = confrontantes.pessoa_id AND TRIM(COALESCE(p.nome, '')) != '')
        """)
        conn.commit()
    except Exception as e_orig:
        logger.warning(f"Aviso na migração de origem/nome dos confrontantes: {e_orig}")


def migrar_entidade_desenhos(conn):
    """
    Migra o modelo legado (matricula_origem_desenho_id em `matriculas`) para a entidade simétrica
    de primeira classe `desenhos` + coluna `desenho_id` em `matriculas`, `pontos`, `segmentos` e `banco_pontos`.
    Idempotente e segura contra mistura de resíduos ocultos em matrículas que já apontavam para outra.
    """
    cursor = conn.cursor()
    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS desenhos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                propriedade_id INTEGER NOT NULL,
                nome TEXT,
                codigo_sigef TEXT,
                area_sigef_ha REAL,
                caminho_arquivo_memorial_sigef TEXT,
                caminho_arquivo_mapa_sigef TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (propriedade_id) REFERENCES propriedades(id) ON DELETE CASCADE
            );
        """)

        cursor.execute("PRAGMA table_info(desenhos)")
        cols_des = {r[1] for r in cursor.fetchall()}
        for col_d, tipo_d in (
            ("codigo_sigef", "TEXT"),
            ("area_sigef_ha", "REAL"),
            ("caminho_arquivo_memorial_sigef", "TEXT"),
            ("caminho_arquivo_mapa_sigef", "TEXT"),
        ):
            if cols_des and col_d not in cols_des:
                cursor.execute(f"ALTER TABLE desenhos ADD COLUMN {col_d} {tipo_d}")

        cursor.execute("PRAGMA table_info(documentos_emitidos)")
        cols_doc = {r[1] for r in cursor.fetchall()}
        if cols_doc and "desenho_id" not in cols_doc:
            cursor.execute("ALTER TABLE documentos_emitidos ADD COLUMN desenho_id INTEGER")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_docs_emitidos_desenho "
            "ON documentos_emitidos(levantamento_id, desenho_id, tipo_peca, confrontante_id, emitido_em DESC)"
        )

        for tabela in ("matriculas", "pontos", "segmentos", "banco_pontos"):
            cursor.execute(f"PRAGMA table_info({tabela})")
            cols = {r[1] for r in cursor.fetchall()}
            if cols and "desenho_id" not in cols:
                cursor.execute(f"ALTER TABLE {tabela} ADD COLUMN desenho_id INTEGER")

        # Índices para performance em consultas por desenho_id
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_desenhos_propriedade ON desenhos (propriedade_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_matriculas_desenho ON matriculas (desenho_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_pontos_desenho_ordem ON pontos (desenho_id, ordem_caminhamento) WHERE desenho_id IS NOT NULL")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_segmentos_desenho ON segmentos (desenho_id) WHERE desenho_id IS NOT NULL")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_banco_pontos_desenho ON banco_pontos (desenho_id) WHERE desenho_id IS NOT NULL")

        # Carrega todas as matrículas para resolver grupos legados e garantir desenho_id
        cursor.execute("PRAGMA table_info(matriculas)")
        cols_mat = {r[1] for r in cursor.fetchall()}
        tem_col_origem = "matricula_origem_desenho_id" in cols_mat
        if tem_col_origem:
            cursor.execute("SELECT id, propriedade_id, desenho_id, matricula_origem_desenho_id FROM matriculas ORDER BY id")
        else:
            cursor.execute("SELECT id, propriedade_id, desenho_id, NULL AS matricula_origem_desenho_id FROM matriculas ORDER BY id")
        mats_rows = cursor.fetchall()

        mats_info = {
            r[0]: {
                "id": r[0],
                "propriedade_id": r[1],
                "desenho_id": r[2],
                "origem_legada": r[3],
            }
            for r in mats_rows
        }

        # Union-Find por propriedade para unir grupos definidos por matricula_origem_desenho_id
        parent = {mid: mid for mid in mats_info}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        derivadas_legadas = {}  # mid -> raiz_grupo
        for mid, info in mats_info.items():
            orig = info["origem_legada"]
            if orig and orig != mid and orig in mats_info and mats_info[orig]["propriedade_id"] == info["propriedade_id"]:
                union(orig, mid)
                derivadas_legadas[mid] = orig

        grupos = {}  # root -> list[mid]
        for mid in mats_info:
            grupos.setdefault(find(mid), []).append(mid)

        # Atribui/cria desenho_id para grupos onde alguma matrícula ainda está sem desenho_id
        for root, mids in grupos.items():
            if not any(mats_info[m]["desenho_id"] is None for m in mids):
                continue
            desenho_existente = next((mats_info[m]["desenho_id"] for m in mids if mats_info[m]["desenho_id"] is not None), None)
            if desenho_existente is None:
                prop_id = mats_info[mids[0]]["propriedade_id"]
                cursor.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)", (prop_id,))
                desenho_existente = cursor.lastrowid
            ph = ",".join("?" * len(mids))
            cursor.execute(f"UPDATE matriculas SET desenho_id = ? WHERE id IN ({ph}) AND desenho_id IS NULL", (desenho_existente, *mids))
            for m in mids:
                if mats_info[m]["desenho_id"] is None:
                    mats_info[m]["desenho_id"] = desenho_existente

        # Migra pontos, segmentos e banco_pontos que têm matricula_id e desenho_id IS NULL
        # Evita misturar resíduos ocultos de matrículas que já apontavam para outra (ex: Mat. 17 -> Mat. 16)
        # quando a matrícula de origem (ou membros principais do desenho) já tem dados naquela tabela.
        for tabela in ("segmentos", "banco_pontos", "pontos"):
            cursor.execute(f"SELECT COUNT(*) FROM {tabela} WHERE desenho_id IS NULL AND matricula_id IS NOT NULL")
            if cursor.fetchone()[0] == 0:
                continue

            # Descobre quais desenhos já têm dados vindos de matrículas não-derivadas
            desenhos_com_principal = set()
            if derivadas_legadas:
                cursor.execute(f"SELECT DISTINCT matricula_id FROM {tabela} WHERE matricula_id IS NOT NULL")
                mats_com_dados = {r[0] for r in cursor.fetchall()}
                for mid_d in mats_com_dados:
                    if mid_d not in derivadas_legadas and mid_d in mats_info and mats_info[mid_d]["desenho_id"]:
                        desenhos_com_principal.add(mats_info[mid_d]["desenho_id"])

            ids_residuos = [
                mid_der
                for mid_der in derivadas_legadas
                if mats_info[mid_der]["desenho_id"] in desenhos_com_principal
            ]
            if ids_residuos:
                ph_res = ",".join("?" * len(ids_residuos))
                cursor.execute(f"""
                    UPDATE {tabela}
                    SET desenho_id = (SELECT m.desenho_id FROM matriculas m WHERE m.id = {tabela}.matricula_id)
                    WHERE desenho_id IS NULL
                      AND matricula_id IS NOT NULL
                      AND matricula_id NOT IN ({ph_res})
                """, tuple(ids_residuos))
            else:
                cursor.execute(f"""
                    UPDATE {tabela}
                    SET desenho_id = (SELECT m.desenho_id FROM matriculas m WHERE m.id = {tabela}.matricula_id)
                    WHERE desenho_id IS NULL AND matricula_id IS NOT NULL
                """)

        # Pontos legados com matricula_id IS NULL mas referenciados por segmentos de um único desenho
        cursor.execute("""
            UPDATE pontos
            SET desenho_id = (
                SELECT MIN(s.desenho_id)
                FROM segmentos s
                WHERE s.desenho_id IS NOT NULL
                  AND (s.ponto_inicio_id = pontos.id OR s.ponto_fim_id = pontos.id)
                HAVING COUNT(DISTINCT s.desenho_id) = 1
            )
            WHERE desenho_id IS NULL
              AND matricula_id IS NULL
              AND EXISTS (
                  SELECT 1 FROM segmentos s
                  WHERE s.desenho_id IS NOT NULL
                    AND (s.ponto_inicio_id = pontos.id OR s.ponto_fim_id = pontos.id)
              )
        """)

        # Zera a coluna legada para não manter fonte divergente após migração
        if tem_col_origem and derivadas_legadas:
            cursor.execute("UPDATE matriculas SET matricula_origem_desenho_id = NULL WHERE matricula_origem_desenho_id IS NOT NULL AND desenho_id IS NOT NULL")

        # Triggers de retrocompatibilidade para inserts legados que informam apenas matricula_id
        for tbl in ("pontos", "segmentos", "banco_pontos"):
            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS trg_{tbl}_auto_desenho
                AFTER INSERT ON {tbl}
                WHEN NEW.desenho_id IS NULL AND NEW.matricula_id IS NOT NULL
                BEGIN
                    UPDATE {tbl}
                    SET desenho_id = (SELECT desenho_id FROM matriculas WHERE id = NEW.matricula_id)
                    WHERE id = NEW.id;
                END;
            """)

        # Backfill idempotente dos metadados SIGEF (código, área e arquivos) das matrículas para `desenhos`
        if {"georreferenciamento", "area_sigef_ha", "caminho_arquivo_memorial_sigef", "caminho_arquivo_mapa_sigef"}.issubset(cols_mat):
            cursor.execute(
                "SELECT id, codigo_sigef, area_sigef_ha, caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef FROM desenhos"
            )
            desenhos_rows = cursor.fetchall() or []
            for d_id, d_cod, d_area, d_mem, d_map in desenhos_rows:
                if d_cod is not None and d_area is not None and d_mem is not None and d_map is not None:
                    continue
                cursor.execute(
                    "SELECT georreferenciamento, area_sigef_ha, caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef "
                    "FROM matriculas WHERE desenho_id = ? ORDER BY id ASC",
                    (d_id,),
                )
                mats_d = cursor.fetchall() or []
                if not mats_d:
                    continue
                codigos_d = []
                areas_d = []
                mem_d = None
                map_d = None
                for m_geo, m_area, m_mem, m_map in mats_d:
                    if isinstance(m_geo, str):
                        g_limpo = m_geo.strip()
                        if g_limpo and len(g_limpo) <= 64 and " " not in g_limpo and g_limpo not in codigos_d:
                            codigos_d.append(g_limpo)
                    if m_area is not None:
                        try:
                            a_num = round(float(m_area), 4)
                            if a_num > 0 and not any(abs(a_num - x) < 1e-4 for x in areas_d):
                                areas_d.append(a_num)
                        except (TypeError, ValueError):
                            pass
                    if mem_d is None and isinstance(m_mem, str) and m_mem.strip():
                        mem_d = m_mem.strip()
                    if map_d is None and isinstance(m_map, str) and m_map.strip():
                        map_d = m_map.strip()

                sets_d = []
                vals_d = []
                if d_cod is None and len(codigos_d) == 1:
                    sets_d.append("codigo_sigef = ?")
                    vals_d.append(codigos_d[0])
                if d_area is None and len(codigos_d) <= 1 and len(areas_d) == 1:
                    sets_d.append("area_sigef_ha = ?")
                    vals_d.append(areas_d[0])
                if d_mem is None and mem_d is not None:
                    sets_d.append("caminho_arquivo_memorial_sigef = ?")
                    vals_d.append(mem_d)
                if d_map is None and map_d is not None:
                    sets_d.append("caminho_arquivo_mapa_sigef = ?")
                    vals_d.append(map_d)
                if sets_d:
                    vals_d.append(d_id)
                    cursor.execute(f"UPDATE desenhos SET {', '.join(sets_d)} WHERE id = ?", tuple(vals_d))

        conn.commit()
    except Exception as e_des:
        logger.warning(f"Aviso na migração da entidade desenhos: {e_des}")


def migrar_remover_colunas_duplicadas_pontos(conn):
    """
    Consolida e remove fisicamente as 4 colunas duplicadas legadas da tabela `pontos` (idempotente):
    - sigma_lat -> sigma_n
    - sigma_lon -> sigma_e
    - sigma_alt -> sigma_z
    - status_correcao -> status_ponto
    Copia todo valor preenchido antes de remover, garantindo zero perda de dados.
    """
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA table_info(pontos)")
        cols = {row[1] for row in cursor.fetchall()}
        legadas = ("sigma_lat", "sigma_lon", "sigma_alt", "status_correcao")
        presentes = [c for c in legadas if c in cols]
        if not presentes:
            return

        if "sigma_lat" in cols and "sigma_n" in cols:
            cursor.execute("UPDATE pontos SET sigma_n = sigma_lat WHERE sigma_n IS NULL AND sigma_lat IS NOT NULL")
        if "sigma_lon" in cols and "sigma_e" in cols:
            cursor.execute("UPDATE pontos SET sigma_e = sigma_lon WHERE sigma_e IS NULL AND sigma_lon IS NOT NULL")
        if "sigma_alt" in cols and "sigma_z" in cols:
            cursor.execute("UPDATE pontos SET sigma_z = sigma_alt WHERE sigma_z IS NULL AND sigma_alt IS NOT NULL")
        if "status_correcao" in cols and "status_ponto" in cols:
            cursor.execute(
                "UPDATE pontos SET status_ponto = 'CORRIGIDO' "
                "WHERE status_correcao = 'CORRIGIDO' AND (status_ponto IS NULL OR status_ponto = 'BRUTO')"
            )

        for col in presentes:
            cursor.execute(f"ALTER TABLE pontos DROP COLUMN {col}")

        conn.commit()
        logger.info(f"[MIGRAÇÃO] Colunas duplicadas consolidadas e removidas de pontos: {', '.join(presentes)}.")
    except Exception as e_rem:
        logger.warning(f"Aviso ao consolidar/remover colunas duplicadas de pontos: {e_rem}")


# Tabelas sincronizadas com a Nuvem (mantida em sincronia com SYNC_TABLES de nuvem_sync.py)
TABELAS_SINCRONIZAVEIS = [
    "pessoas", "profissionais", "clientes", "cliente_documentos", "propriedades", "propriedade_clientes",
    "desenhos", "matriculas", "levantamentos", "pontos", "segmentos", "pendencias", "confrontantes",
    "banco_pontos", "anuencias_confrontantes", "confrontante_coproprietarios", "confrontante_envolvidos_usufruto",
    "alteracoes_sigef", "arquivos_enviados_ia"
]

_SQL_AGORA_UTC = "strftime('%Y-%m-%d %H:%M:%f','now')"


def migrar_sincronizacao_updated_at_e_lapides(conn):
    """
    Prepara o SQLite para o merge por registro com a Nuvem (idempotente):
    - coluna updated_at (UTC, ms) em cada tabela sincronizada, carimbada por triggers em todo INSERT/UPDATE;
    - lápide automática em registros_excluidos para todo DELETE (inclusive cascatas por FK),
      removida se o mesmo id for reinserido;
    - registros_excluidos.enviado_nuvem para só reenviar à nuvem lápides ainda não confirmadas.
    """
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA table_info(registros_excluidos)")
        cols_exc = {r[1] for r in cursor.fetchall()}
        if cols_exc and "enviado_nuvem" not in cols_exc:
            cursor.execute("ALTER TABLE registros_excluidos ADD COLUMN enviado_nuvem INTEGER DEFAULT 0")

        for t in TABELAS_SINCRONIZAVEIS:
            cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,))
            if not cursor.fetchone():
                continue
            cursor.execute(f"PRAGMA table_info({t})")
            cols = {r[1] for r in cursor.fetchall()}
            if "id" not in cols:
                continue
            if "updated_at" not in cols:
                cursor.execute(f"ALTER TABLE {t} ADD COLUMN updated_at TEXT")

            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS trg_sync_{t}_ai AFTER INSERT ON {t}
                BEGIN
                    UPDATE {t} SET updated_at = {_SQL_AGORA_UTC} WHERE id = NEW.id AND updated_at IS NULL;
                    DELETE FROM registros_excluidos WHERE tabela = '{t}' AND registro_id = NEW.id;
                END;
            """)
            # Só carimba quando quem atualizou NÃO definiu um updated_at novo (o pull da nuvem define o dela)
            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS trg_sync_{t}_au AFTER UPDATE ON {t}
                WHEN NEW.updated_at IS OLD.updated_at OR NEW.updated_at IS NULL
                BEGIN
                    UPDATE {t} SET updated_at = {_SQL_AGORA_UTC} WHERE id = NEW.id;
                END;
            """)
            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS trg_sync_{t}_ad AFTER DELETE ON {t}
                BEGIN
                    INSERT INTO registros_excluidos (tabela, registro_id, excluido_em, enviado_nuvem)
                    SELECT '{t}', OLD.id, strftime('%Y-%m-%d %H:%M:%S','now'), 0
                    WHERE NOT EXISTS (SELECT 1 FROM registros_excluidos WHERE tabela = '{t}' AND registro_id = OLD.id);
                END;
            """)
        conn.commit()
        logger.info("[MIGRAÇÃO] Colunas updated_at e triggers de sincronização verificados/criados.")
    except Exception as e:
        logger.warning(f"Aviso na migração de sincronização (updated_at/lápides): {e}")
