-- A Meta Brasil não tem sandbox: a URL "de teste" é a API de verdade. Uma
-- cópia do banco que acordasse com a Meta ligada imprimiria e despacharia
-- livro de verdade no primeiro pedido aprovado. Simular pedidos deixa o
-- frete e os preços chegarem (leitura) e segura todo o resto.
-- O DO protege o banco cujo módulo ainda não ganhou a coluna (versão < 2.6).
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
              WHERE table_name = 'res_company'
                AND column_name = 'metabrasil_simulate_orders') THEN
    UPDATE res_company SET metabrasil_simulate_orders = true;
  END IF;
END $$;
