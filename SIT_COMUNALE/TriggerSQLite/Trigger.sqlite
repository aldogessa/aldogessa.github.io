--- DELETE
CREATE TRIGGER aggiorna_geometria_pratica_delete AFTER DELETE ON PARTICELLE_PRATICA
BEGIN
update PRATICHE_EDILIZIE
SET  geom =
          (
          SELECT St_multi(St_Union(geom)) FROM particelle_pratica WHERE particelle_pratica.id_pratiche = OLD.id_pratiche
          )
where id = OLD.id_pratiche;
END

--- INSERT
CREATE TRIGGER aggiorna_geometria_pratica_insert AFTER INSERT ON PARTICELLE_PRATICA
BEGIN
update PRATICHE_EDILIZIE
SET  geom =
            (
            SELECT St_multi(St_Union(geom)) FROM PARTICELLE_PRATICA WHERE particelle_pratica.id_pratiche = NEW.id_pratiche
            ) 
where id = NEW.id_pratiche;
END

--- UPDATE
CREATE TRIGGER aggiorna_geometria_pratica_update AFTER UPDATE OF id_pratiche ON PARTICELLE_PRATICA
BEGIN
update pratiche_edilizie
SET  geom =
          (
          SELECT St_multi(St_Union(geom)) FROM particelle_pratica WHERE particelle_pratica.id_pratiche = NEW.id_pratiche
          ) 
where id = NEW.id_pratiche;

update pratiche_edilizie
SET  geom = 
            (SELECT St_multi(St_Union(geom)) FROM particelle_pratica WHERE particelle_pratica.id_pratiche = OLD.id_pratiche)
where id = OLD.id_pratiche;
END
