# All data: users, treks, bookings.
resource "aws_db_subnet_group" "main" {
  name       = "mounttrave"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_instance" "main" {
  #checkov:skip=CKV_AWS_157:A second copy in another zone doubles the price
  #checkov:skip=CKV_AWS_161:The app signs in with a password from Parameter Store
  #checkov:skip=CKV_AWS_118:Enhanced monitoring is charged
  #checkov:skip=CKV_AWS_129:Database logs are charged per GB
  #checkov:skip=CKV2_AWS_30:Query logs could contain personal data
  #checkov:skip=CKV_AWS_353:Performance Insights is not needed at this size
  #checkov:skip=CKV_AWS_293:`aws.sh destroy` must be able to remove everything; it asks first
  identifier     = "mounttrave"
  engine         = "postgres"
  engine_version = "16" # the same as in docker-compose.yml and CI
  instance_class = "db.t4g.micro"

  allocated_storage = 20 # GB, the minimum. No max_allocated_storage, so it can't grow by itself
  storage_type      = "gp3"
  storage_encrypted = true

  db_name             = "mounttrave"
  username            = "mounttrave"
  password_wo         = ephemeral.aws_ssm_parameter.db_password.value
  password_wo_version = 1

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.database.id]
  publicly_accessible    = false

  backup_retention_period    = 1 # days
  copy_tags_to_snapshot      = true
  auto_minor_version_upgrade = true

  # `destroy` leaves nothing behind that costs money, so it also deletes the data. aws.sh warns about it.
  skip_final_snapshot = true
}
