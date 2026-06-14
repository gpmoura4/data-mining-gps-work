-- migrations/0001_relabel_tipo_arquivo.sql
-- Feature: 004-reingest-dataset
--
-- Descarta o dataset antigo e troca o domínio de rótulos de `tipo_arquivo`
-- para os nomes exatos das subpastas de origem do novo dataset.
--
-- ORDEM OBRIGATÓRIA: TRUNCATE ANTES da troca da constraint.
--   As linhas antigas têm tipo_arquivo ('full'/'training'/'sem_resposta') que
--   VIOLARIAM o novo CHECK; adicionar a constraint com essas linhas presentes
--   falharia na validação. Por isso esvaziamos as tabelas primeiro.
--
-- ATOMICIDADE: este arquivo contém apenas statements (sem BEGIN/COMMIT) para
--   poder ser executado dentro de uma transação de teste com rollback. Em
--   produção, rode-o atomicamente:
--       psql --single-transaction -f migrations/0001_relabel_tipo_arquivo.sql
--
-- IDEMPOTÊNCIA: seguro para reexecução (TRUNCATE de tabela vazia é no-op;
--   DROP ... IF EXISTS seguido de ADD recria a constraint sem erro).

-- 1. Descarta dados antigos (cascateia para todas as partições)
TRUNCATE TABLE gps.bus_tracking;

-- 2. Reseta o controle de idempotência (FR-002): todos os arquivos serão reprocessados
TRUNCATE TABLE gps.pipeline_processed_files;

-- 3. Troca o domínio de rótulos para as subpastas do novo dataset
ALTER TABLE gps.bus_tracking DROP CONSTRAINT IF EXISTS chk_tipo;
ALTER TABLE gps.bus_tracking
    ADD CONSTRAINT chk_tipo
    CHECK (tipo_arquivo IN ('teste', 'testes sem resposta', 'treino'));

-- 4. Atualiza a documentação da coluna
COMMENT ON COLUMN gps.bus_tracking.tipo_arquivo IS
    'Rótulo derivado da subpasta de origem do dataset: teste | testes sem resposta | treino';
